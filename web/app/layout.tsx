import './style.css'

export const metadata = { title: 'Spool — Media workspace', description: 'Ask questions across your local media.' }

export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>
}
