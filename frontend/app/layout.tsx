import "./style.css";
export const metadata = {
  title: "ESG Knowledge Copilot",
  description: "Your workspace for ESG documents and source-grounded answers.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
