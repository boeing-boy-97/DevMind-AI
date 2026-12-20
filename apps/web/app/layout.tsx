import "./globals.css";
import Sidebar from "../components/navigation/Sidebar";
export const metadata = { title: "DevMind AI", description: "Autonomous Software Engineering OS" };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (<html lang="en"><body><div className="shell"><Sidebar /><main className="main">{children}</main></div></body></html>);
}
