import "./globals.css";

export const metadata = { title: "Strategy Backtester" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500&family=IBM+Plex+Serif:wght@600&display=swap" />
      </head>
      <body><main>{children}</main></body>
    </html>
  );
}
