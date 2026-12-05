import { ShortLink } from "@/features/navigation/short-link";

/** Forwards /formats/{id}, as notifications link it, to the format's real page. */
export default async function Page({ params }: { params: Promise<{ formatId: string }> }) {
  const { formatId } = await params;
  return <ShortLink kind="format" id={formatId} />;
}
