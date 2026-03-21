import { useState, useEffect } from "react"
import { useNavigate } from "react-router-dom"
import { useTranslation } from "react-i18next"
import {
  CalendarDays,
  Radar,
  Search,
  Settings,
  Sun,
  Moon,
  LogOut,
} from "lucide-react"
import { useTheme } from "@/hooks/use-theme"
import { useAuth } from "@/auth/AuthContext"
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command"

export function CommandPalette() {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const { t } = useTranslation()
  const { theme, setTheme } = useTheme()
  const { logout } = useAuth()

  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        setOpen((open) => !open)
      }
    }
    document.addEventListener("keydown", down)
    return () => document.removeEventListener("keydown", down)
  }, [])

  const runCommand = (command: () => void) => {
    setOpen(false)
    command()
  }

  return (
    <CommandDialog open={open} onOpenChange={setOpen}>
      <CommandInput placeholder={t("commandPalette.placeholder")} />
      <CommandList>
        <CommandEmpty>{t("commandPalette.noResults")}</CommandEmpty>
        <CommandGroup heading={t("commandPalette.navigation")}>
          <CommandItem onSelect={() => runCommand(() => navigate("/"))}>
            <CalendarDays className="size-4 mr-2" />
            <span>{t("nav.dailyBriefing")}</span>
          </CommandItem>
          <CommandItem onSelect={() => runCommand(() => navigate("/my-opportunities"))}>
            <Radar className="size-4 mr-2" />
            <span>{t("nav.myOpportunities")}</span>
          </CommandItem>
          <CommandItem onSelect={() => runCommand(() => navigate("/explore"))}>
            <Search className="size-4 mr-2" />
            <span>{t("nav.explore")}</span>
          </CommandItem>
          <CommandItem onSelect={() => runCommand(() => navigate("/settings"))}>
            <Settings className="size-4 mr-2" />
            <span>{t("nav.settings")}</span>
          </CommandItem>
        </CommandGroup>
        <CommandSeparator />
        <CommandGroup heading={t("commandPalette.actions")}>
          <CommandItem
            onSelect={() =>
              runCommand(() =>
                setTheme(theme === "dark" ? "light" : "dark")
              )
            }
          >
            {theme === "dark" ? (
              <Sun className="size-4 mr-2" />
            ) : (
              <Moon className="size-4 mr-2" />
            )}
            <span>{t("commandPalette.toggleTheme")}</span>
          </CommandItem>
          <CommandItem onSelect={() => runCommand(() => logout())}>
            <LogOut className="size-4 mr-2" />
            <span>{t("nav.logout")}</span>
          </CommandItem>
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  )
}
