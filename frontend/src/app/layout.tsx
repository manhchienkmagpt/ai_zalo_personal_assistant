import "./style.css";
import Shell from "@/components/Shell";
export const metadata = {
  title: "Tấm · Trợ lý Zalo cá nhân",
  icons: { icon: "/tam-student.png" },
  description: "Người bạn đồng hành cùng những ký ức của bạn.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
