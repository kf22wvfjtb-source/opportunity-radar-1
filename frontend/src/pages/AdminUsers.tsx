import { useState, useEffect, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { adminUserApi } from "@/api/endpoints";
import { useAuth } from "@/auth/AuthContext";
import type { AdminUser } from "@/api/types";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { Mail, MailX, Github } from "lucide-react";

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function AdminUsers() {
  const { t } = useTranslation();
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const fetchUsers = useCallback(async () => {
    try {
      const resp = await adminUserApi.list();
      setUsers(resp.data.users);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchUsers();
  }, [fetchUsers]);

  const handleStatusToggle = async (user: AdminUser) => {
    setUpdatingId(user.id);
    try {
      await adminUserApi.updateStatus(user.id, !user.is_active);
      setUsers((prev) =>
        prev.map((u) =>
          u.id === user.id ? { ...u, is_active: !u.is_active } : u
        )
      );
    } finally {
      setUpdatingId(null);
    }
  };

  const handleRoleToggle = async (user: AdminUser) => {
    setUpdatingId(user.id);
    try {
      await adminUserApi.updateRole(user.id, !user.is_admin);
      setUsers((prev) =>
        prev.map((u) =>
          u.id === user.id ? { ...u, is_admin: !u.is_admin } : u
        )
      );
    } finally {
      setUpdatingId(null);
    }
  };

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-8 w-64" />
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-14 w-full" />
        ))}
      </div>
    );
  }

  const isSelf = (id: string) => currentUser?.id === id;

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-2xl font-bold">{t("adminUsers.title")}</h2>
        <p className="text-sm text-muted-foreground">
          {t("adminUsers.subtitle", { count: users.length })}
        </p>
      </div>

      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("adminUsers.name")}</TableHead>
              <TableHead>{t("adminUsers.email")}</TableHead>
              <TableHead className="text-center">{t("adminUsers.verified")}</TableHead>
              <TableHead className="text-center">{t("adminUsers.admin")}</TableHead>
              <TableHead className="text-center">{t("adminUsers.active")}</TableHead>
              <TableHead>{t("adminUsers.lastLogin")}</TableHead>
              <TableHead>{t("adminUsers.registered")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {users.map((user) => (
              <TableRow key={user.id} className={!user.is_active ? "opacity-50" : ""}>
                <TableCell>
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{user.display_name}</span>
                    {user.oauth_provider && (
                      <Tooltip>
                        <TooltipTrigger>
                          <Github className="size-3.5 text-muted-foreground" />
                        </TooltipTrigger>
                        <TooltipContent>{user.oauth_provider}</TooltipContent>
                      </Tooltip>
                    )}
                  </div>
                </TableCell>
                <TableCell className="text-muted-foreground text-sm">
                  {user.email}
                </TableCell>
                <TableCell className="text-center">
                  {user.is_email_verified ? (
                    <Mail className="size-4 text-green-500 mx-auto" />
                  ) : (
                    <MailX className="size-4 text-muted-foreground/40 mx-auto" />
                  )}
                </TableCell>
                <TableCell className="text-center">
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <div className="flex justify-center">
                        <Switch
                          checked={user.is_admin}
                          disabled={isSelf(user.id) || updatingId === user.id}
                          onCheckedChange={() => handleRoleToggle(user)}
                          className="scale-90"
                        />
                      </div>
                    </TooltipTrigger>
                    {isSelf(user.id) && (
                      <TooltipContent>{t("adminUsers.cannotChangeSelf")}</TooltipContent>
                    )}
                  </Tooltip>
                </TableCell>
                <TableCell className="text-center">
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <div className="flex justify-center">
                        <Switch
                          checked={user.is_active}
                          disabled={isSelf(user.id) || updatingId === user.id}
                          onCheckedChange={() => handleStatusToggle(user)}
                          className="scale-90"
                        />
                      </div>
                    </TooltipTrigger>
                    {isSelf(user.id) && (
                      <TooltipContent>{t("adminUsers.cannotChangeSelf")}</TooltipContent>
                    )}
                  </Tooltip>
                </TableCell>
                <TableCell className="text-sm text-muted-foreground">
                  {formatDateTime(user.last_login_at)}
                </TableCell>
                <TableCell className="text-sm text-muted-foreground">
                  {formatDate(user.created_at)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
