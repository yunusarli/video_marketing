import { ShortLink } from "@/features/navigation/short-link";

/** Forwards /videos/{id}, as notifications link it, to the video on its format's page. */
export default async function Page({ params }: { params: Promise<{ videoId: string }> }) {
  const { videoId } = await params;
  return <ShortLink kind="video" id={videoId} />;
}
