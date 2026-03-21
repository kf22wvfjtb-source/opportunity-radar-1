import { useLocation, useNavigate } from "react-router-dom"
import { useTranslation } from "react-i18next"
import {
  Activity,
  CalendarDays,
  Database,
  Search,
  Settings,
  Settings2,
  Radar,
  LogOut,
  ChevronsUpDown,
  Users,
  TicketCheck,
  Inbox,
  LayoutDashboard,
} from "lucide-react"
import { useAuth } from "@/auth/AuthContext"
import { NotificationBell } from "@/components/notification-bell"
import { FeedbackDialog } from "@/components/feedback-dialog"
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuItem,
  SidebarMenuButton,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"

function getInitials(name: string): string {
  return name
    .split(/\s+/)
    .map((part) => part[0])
    .join("")
    .toUpperCase()
    .slice(0, 2)
}

const mainNavItems = [
  { path: "/", labelKey: "nav.dailyBriefing", icon: CalendarDays },
  { path: "/my-opportunities", labelKey: "nav.myOpportunities", icon: Radar },
  { path: "/explore", labelKey: "nav.explore", icon: Search },
] as const

const adminNavItems = [

  { path: "/admin/sources", labelKey: "nav.adminSources", icon: Settings2 },
  { path: "/admin/pipeline", labelKey: "nav.pipeline", icon: Activity },
  { path: "/admin/users", labelKey: "nav.adminUsers", icon: Users },
  { path: "/admin/invite-codes", labelKey: "nav.adminInviteCodes", icon: TicketCheck },
  { path: "/admin/data", labelKey: "nav.adminData", icon: Database },
  { path: "/admin/feedback", labelKey: "nav.adminFeedback", icon: Inbox },
  { path: "/admin/architecture", labelKey: "nav.adminArchitecture", icon: LayoutDashboard },
] as const

export function AppSidebar() {
  const location = useLocation()
  const navigate = useNavigate()
  const { t } = useTranslation()
  const { user, logout } = useAuth()

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton
              size="lg"
              className="cursor-default hover:bg-transparent active:bg-transparent"
              tooltip="OpportunityRadar"
            >
              <div className="bg-sidebar-primary text-sidebar-primary-foreground flex aspect-square size-8 items-center justify-center rounded-lg">
                <Radar className="size-4" />
              </div>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-semibold">OpportunityRadar</span>
              </div>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>{t("nav.mySpace")}</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {/* Daily Briefing */}
              {mainNavItems.slice(0, 1).map((item) => {
                const isActive = location.pathname === item.path
                return (
                  <SidebarMenuItem key={item.path}>
                    <SidebarMenuButton
                      isActive={isActive}
                      tooltip={t(item.labelKey)}
                      onClick={() => navigate(item.path)}
                    >
                      <item.icon />
                      <span>{t(item.labelKey)}</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )
              })}
              {/* My Opportunities + Explore (tour target) */}
              <div data-tour="sidebar-nav-links">
                {mainNavItems.slice(1).map((item) => {
                  const isActive = location.pathname === item.path
                  return (
                    <SidebarMenuItem key={item.path}>
                      <SidebarMenuButton
                        isActive={isActive}
                        tooltip={t(item.labelKey)}
                        onClick={() => navigate(item.path)}
                      >
                        <item.icon />
                        <span>{t(item.labelKey)}</span>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  )
                })}
              </div>
              {user?.is_admin && adminNavItems.map((item) => {
                const isActive = location.pathname === item.path || location.pathname.startsWith(item.path + "/")
                return (
                  <SidebarMenuItem key={item.path}>
                    <SidebarMenuButton
                      isActive={isActive}
                      tooltip={t(item.labelKey)}
                      onClick={() => navigate(item.path)}
                    >
                      <item.icon />
                      <span>{t(item.labelKey)}</span>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )
              })}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <NotificationBell />
          </SidebarMenuItem>
          <SidebarMenuItem>
            <FeedbackDialog />
          </SidebarMenuItem>
          <SidebarMenuItem>
            <SidebarMenuButton
              isActive={location.pathname === "/settings"}
              tooltip={t("nav.settings")}
              onClick={() => navigate("/settings")}
            >
              <Settings />
              <span>{t("nav.settings")}</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
          {user && (
            <SidebarMenuItem>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <SidebarMenuButton
                    size="lg"
                    tooltip={user.display_name}
                  >
                    <Avatar className="size-8 rounded-lg">
                      <AvatarFallback className="rounded-lg">
                        {getInitials(user.display_name)}
                      </AvatarFallback>
                    </Avatar>
                    <div className="grid flex-1 text-left text-sm leading-tight">
                      <span className="truncate font-semibold">
                        {user.display_name}
                      </span>
                      <span className="truncate text-xs text-muted-foreground">
                        {user.email}
                      </span>
                    </div>
                    <ChevronsUpDown className="ml-auto size-4" />
                  </SidebarMenuButton>
                </DropdownMenuTrigger>
                <DropdownMenuContent
                  className="w-(--radix-dropdown-menu-trigger-width) min-w-56 rounded-lg"
                  side="top"
                  align="end"
                  sideOffset={4}
                >
                  <DropdownMenuItem onClick={logout}>
                    <LogOut />
                    {t("nav.logout")}
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </SidebarMenuItem>
          )}
        </SidebarMenu>
      </SidebarFooter>
    </Sidebar>
  )
}
