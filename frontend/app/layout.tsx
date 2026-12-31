import Link from "next/link";
import ThemeToggle from "@/components/ThemeToggle";
import "./globals.css";

export const metadata = { title: "Strategy Backtester" };

// Runs before the page paints, so there is no flash of the wrong theme
const setTheme = `try{var t=localStorage.getItem("theme")}catch(e){}
document.documentElement.dataset.theme=t||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light")`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: setTheme }} />
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap" />
      </head>
      <body className="min-h-screen font-sans antialiased">
        <header className="border-b border-rule bg-card">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
            <Link href="/" className="text-lg font-semibold">
              <span className="text-accent">▲</span> Backtester
            </Link>
            <ThemeToggle />
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-5 pb-20 pt-10">{children}</main>
      </body>
    </html>
  );
}
