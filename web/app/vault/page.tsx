import type { Metadata } from "next";
import { VaultBrowser } from "@/components/VaultBrowser";
import { requireLogin } from "@/lib/require-login";

export const metadata: Metadata = { title: "Kho của tôi" };

export default async function VaultPage() {
  await requireLogin("/vault");
  return (
    <>
      <div className="section-head">
        <h2>Kho của tôi</h2>
        <span className="meta">Bài đã lưu, tìm theo tiêu đề, tóm tắt, ghi chú và tag</span>
      </div>
      <VaultBrowser />
    </>
  );
}
