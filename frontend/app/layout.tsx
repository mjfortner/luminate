import type { Metadata } from "next";
import "./globals.css";
import { PHProvider } from "./providers";

export const metadata: Metadata = {
  title: "Luminate - AI-Powered Course Generator",
  description: "Transform any PDF into an interactive learning experience with AI-generated courses, quizzes, and flashcards.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  console.log('🏗️ RootLayout rendering with children (no AuthProvider)')
  
  return (
    <html lang="en" className="scroll-smooth">
      <body className="min-h-screen bg-gray-50 font-sans antialiased">
        <PHProvider>
          <div className="min-h-screen">
            {children}
          </div>
        </PHProvider>
      </body>
    </html>
  );
}
