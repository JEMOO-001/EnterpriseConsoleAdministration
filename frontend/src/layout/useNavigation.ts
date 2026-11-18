import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'

const mobileQuery = window.matchMedia('(max-width: 800px)')
const subscribe = (callback: () => void) => {
  mobileQuery.addEventListener('change', callback)
  return () => mobileQuery.removeEventListener('change', callback)
}
const getSnapshot = () => mobileQuery.matches

export function useNavigation() {
  const isMobile = useSyncExternalStore(subscribe, getSnapshot, () => false)
  const [open, setOpen] = useState(false)
  const menuButton = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)

  const close = useCallback(() => {
    setOpen(false)
    if (isMobile) window.requestAnimationFrame(() => menuButton.current?.focus())
  }, [isMobile])

  useEffect(() => {
    if (!isMobile || !open) return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    panel.current?.querySelector<HTMLButtonElement>('button')?.focus()

    function handleKey(event: KeyboardEvent) {
      if (event.key === 'Escape') close()
      if (event.key !== 'Tab') return
      const controls = panel.current?.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input',
      )
      if (!controls?.length) return
      const first = controls[0]
      const last = controls[controls.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('keydown', handleKey)
      document.body.style.overflow = previousOverflow
    }
  }, [close, isMobile, open])

  return {
    open: isMobile && open,
    isMobile,
    menuButton,
    panel,
    close,
    toggle: () => setOpen((value) => !value),
  }
}
