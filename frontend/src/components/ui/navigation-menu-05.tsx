import { Blocks, MessageSquare, FolderOpen, type LucideIcon } from 'lucide-react'
import { NavLink } from 'react-router-dom'

interface NavigationItem {
  title: string
  href: string
  icon: LucideIcon
}

const navigationMenuItems: NavigationItem[] = [
  { title: 'Build Agent', href: '/', icon: Blocks },
  { title: 'Chat', href: '/chat', icon: MessageSquare },
  { title: 'Artifacts', href: '/artifacts', icon: FolderOpen },
]

export default function NavigationMenuWithActiveItem() {
  return (
    <nav aria-label="Main navigation" className="flex items-center gap-1 sm:gap-6">
      {navigationMenuItems.map((item) => (
        <NavLink
          key={item.title}
          to={item.href}
          end={item.href === '/'}
          aria-label={item.title}
          className={({ isActive }) =>
            `group relative inline-flex h-11 w-max items-center justify-center gap-2.5 px-2 py-2 text-sm font-medium transition-colors duration-200 before:absolute before:inset-x-2 before:bottom-0 before:h-[2px] before:origin-center before:transition-transform before:duration-200 ${
              isActive
                ? 'text-white before:scale-x-100 before:bg-white'
                : 'text-neutral-500 before:scale-x-0 before:bg-white hover:text-white hover:before:scale-x-100 focus-visible:text-white focus-visible:before:scale-x-100'
            } focus-visible:outline-none focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white/60`}
        >
          <item.icon className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="hidden sm:inline">{item.title}</span>
        </NavLink>
      ))}
    </nav>
  )
}
