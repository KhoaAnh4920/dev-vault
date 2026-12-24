import Link from "next/link";

export default function NotFound() {
  return (
    <div className="empty">
      <p>Không tìm thấy trang này.</p>
      <Link href="/" className="button">
        Về trang chủ
      </Link>
    </div>
  );
}
