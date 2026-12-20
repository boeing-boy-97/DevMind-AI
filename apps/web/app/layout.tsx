import "./globals.css";
import Sidebar from "../components/navigation/Sidebar";
import Topbar from "../components/navigation/Topbar";

export const metadata = {
  title: "DevMind AI — Autonomous Software Engineering OS",
  description:
    "Run a software engineering organisation: plan, build, test, secure, deploy and remember — with agents working on real repositories.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="shell">
          <Sidebar />
          <div className="col">
            <Topbar />
            <main className="main">{children}</main>
          </div>
        </div>
      </body>
    </html>
  );
}
