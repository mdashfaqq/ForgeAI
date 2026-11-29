import { Link } from 'react-router-dom'
import { Bot } from 'lucide-react'
import NavigationMenuWithActiveItem from '@/components/ui/navigation-menu-05'

export default function Layout({ children }: { children: React.ReactNode }) {

  return (
    <div className="min-h-screen bg-transparent">
      <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-black/80 backdrop-blur-2xl">
        <div className="mx-auto max-w-[1440px] px-5 sm:px-8">
          <div className="flex h-[72px] items-center justify-between">
            <Link to="/" className="group flex items-center gap-3">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 bg-white/[0.055] shadow-[0_0_24px_rgba(255,255,255,0.04)]">
                <Bot className="h-[18px] w-[18px] text-white transition-transform duration-300 group-hover:scale-105" />
              </span>
              <div>
                <h1 className="text-[15px] font-semibold tracking-[0.16em] text-white">FORGEAI</h1>
                <p className="mt-0.5 text-[10px] uppercase tracking-[0.2em] text-neutral-600">Agent studio</p>
              </div>
            </Link>

            <NavigationMenuWithActiveItem />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-5 py-8 sm:px-8 lg:py-10">
        {children}
      </main>
    </div>
  )
}
