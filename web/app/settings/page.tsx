import type { Metadata } from "next";
import { SessionSection } from "@/components/SessionSection";
import { TasteForm } from "@/components/TasteForm";
import { requireLogin } from "@/lib/require-login";

export const metadata: Metadata = { title: "Gu & Cài đặt" };

export default async function SettingsPage() {
  await requireLogin("/settings");
  return (
    <div className="article" style={{ maxWidth: 820 }}>
      <div className="section-head">
        <h2>Gu &amp; Cài đặt</h2>
      </div>
      <TasteForm />
      <SessionSection />
    </div>
  );
}
