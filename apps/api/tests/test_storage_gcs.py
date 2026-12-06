from datetime import timedelta

from vmp.storage import GcsStorage


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name = bucket, name

    def upload_from_string(self, data, content_type=None):
        self.bucket.objects[self.name] = (data, content_type)

    def upload_from_filename(self, filename, content_type=None):
        with open(filename, "rb") as handle:
            self.bucket.objects[self.name] = (handle.read(), content_type)

    def download_as_bytes(self):
        return self.bucket.objects[self.name][0]

    def exists(self):
        return self.name in self.bucket.objects

    def delete(self):
        del self.bucket.objects[self.name]

    def generate_signed_url(self, **kwargs):
        self.bucket.signed.append(kwargs)
        return f"https://storage.example/{self.name}?signed"


class FakeBucket:
    def __init__(self):
        self.objects, self.signed = {}, []

    def blob(self, name):
        return FakeBlob(self, name)


class KeyCredentials:
    """A service-account key file: it can sign by itself."""

    def sign_bytes(self, data):
        return b"signature"


class VmCredentials:
    """The credentials of a VM: a token, but no private key."""

    service_account_email = "vmp@project.iam.gserviceaccount.com"
    token = None

    def refresh(self, request):
        self.token = "fresh-token"


class FakeClient:
    def __init__(self, credentials):
        self._credentials = credentials
        self.the_bucket = FakeBucket()

    def bucket(self, name):
        return self.the_bucket


def test_files_are_saved_read_and_deleted(tmp_path):
    client = FakeClient(KeyCredentials())
    storage = GcsStorage("bucket", client=client)
    storage.save("projects/a/shot.png", b"png", "image/png")
    path = tmp_path / "video.mp4"
    path.write_bytes(b"mp4")
    storage.save_file("projects/a/video.mp4", path, "video/mp4")

    assert storage.read("projects/a/shot.png") == b"png"
    assert client.the_bucket.objects["projects/a/video.mp4"] == (b"mp4", "video/mp4")
    assert storage.exists("projects/a/shot.png")
    storage.delete("projects/a/shot.png")
    storage.delete("projects/a/shot.png")
    assert not storage.exists("projects/a/shot.png")


def test_a_key_file_signs_links_by_itself():
    client = FakeClient(KeyCredentials())
    url = GcsStorage("bucket", client=client).url("k.mp4", timedelta(hours=1))
    assert url == "https://storage.example/k.mp4?signed"
    assert client.the_bucket.signed == [
        {"version": "v4", "expiration": timedelta(hours=1), "method": "GET"}
    ]


def test_on_a_vm_links_are_signed_through_the_service_account():
    client = FakeClient(VmCredentials())
    GcsStorage("bucket", client=client, auth_request=object()).url("k.mp4")
    signed = client.the_bucket.signed[0]
    assert signed["service_account_email"] == "vmp@project.iam.gserviceaccount.com"
    assert signed["access_token"] == "fresh-token"


def test_a_bucket_has_no_local_path_for_a_file():
    assert GcsStorage("bucket", client=FakeClient(KeyCredentials())).local_path("k.mp4") is None
