import { ShortLink } from "@/features/navigation/short-link";

/** Forwards /profiles/{id}[/section], as notifications link it, to the profile's real page. */
export default async function Page({
  params,
}: {
  params: Promise<{ profileId: string; rest?: string[] }>;
}) {
  const { profileId, rest } = await params;
  return <ShortLink kind="profile" id={profileId} rest={rest} />;
}
