import { useState, useEffect, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { adminDataApi } from "@/api/endpoints";
import type { ColumnSchema } from "@/api/types";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
  DialogDescription,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  ArrowLeft,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Pencil,
  Plus,
  Search,
  Trash2,
} from "lucide-react";

// Max visible columns in table (to avoid horizontal overflow)
const MAX_TABLE_COLS = 8;

function truncate(val: any, maxLen = 100): string {
  if (val === null || val === undefined) return "—";
  const s = typeof val === "object" ? JSON.stringify(val) : String(val);
  return s.length > maxLen ? s.slice(0, maxLen) + "..." : s;
}

// ---------------------------------------------------------------------------
// Record Form Dialog
// ---------------------------------------------------------------------------

function RecordFormDialog({
  open,
  onOpenChange,
  columns,
  record,
  onSave,
  saving,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  columns: ColumnSchema[];
  record: Record<string, any> | null; // null = create mode
  onSave: (data: Record<string, any>) => void;
  saving: boolean;
}) {
  const { t } = useTranslation();
  const isEdit = record !== null;
  const [formData, setFormData] = useState<Record<string, any>>({});
  const [jsonErrors, setJsonErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (open) {
      setFormData(record ?? {});
      setJsonErrors({});
    }
  }, [open, record]);

  const editableColumns = columns.filter((col) => {
    if (col.type === "vector") return false;
    if (isEdit && col.is_primary_key) return false;
    return true;
  });

  const handleChange = (name: string, value: any) => {
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleJsonChange = (name: string, text: string) => {
    setFormData((prev) => ({ ...prev, [name]: text }));
    try {
      JSON.parse(text);
      setJsonErrors((prev) => {
        const next = { ...prev };
        delete next[name];
        return next;
      });
    } catch {
      setJsonErrors((prev) => ({ ...prev, [name]: "Invalid JSON" }));
    }
  };

  const handleSubmit = () => {
    if (Object.keys(jsonErrors).length > 0) return;

    // Parse JSON string fields back to objects
    const parsed: Record<string, any> = {};
    for (const col of editableColumns) {
      const key = col.name;
      let val = formData[key];
      if (val === undefined || val === "") {
        if (col.is_nullable || col.has_default) {
          val = null;
        } else {
          continue;
        }
      }
      if (col.type === "json" && typeof val === "string") {
        try {
          val = JSON.parse(val);
        } catch {
          return; // shouldn't happen due to validation
        }
      }
      parsed[key] = val;
    }
    onSave(parsed);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {isEdit ? t("adminData.editRecord") : t("adminData.newRecord")}
          </DialogTitle>
          <DialogDescription>
            {isEdit
              ? t("adminData.editRecordDesc")
              : t("adminData.newRecordDesc")}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {editableColumns.map((col) => (
            <div key={col.name} className="space-y-1.5">
              <Label className="flex items-center gap-2">
                {col.name}
                {!col.is_nullable && !col.has_default && (
                  <span className="text-destructive text-xs">*</span>
                )}
                <span className="text-xs text-muted-foreground">
                  ({col.type})
                </span>
              </Label>

              {col.type === "boolean" ? (
                <Switch
                  checked={!!formData[col.name]}
                  onCheckedChange={(v) => handleChange(col.name, v)}
                />
              ) : col.type === "json" ? (
                <div>
                  <Textarea
                    className="font-mono text-sm min-h-[120px]"
                    value={
                      typeof formData[col.name] === "object" &&
                      formData[col.name] !== null
                        ? JSON.stringify(formData[col.name], null, 2)
                        : formData[col.name] ?? ""
                    }
                    onChange={(e) =>
                      handleJsonChange(col.name, e.target.value)
                    }
                  />
                  {jsonErrors[col.name] && (
                    <p className="text-sm text-destructive mt-1">
                      {jsonErrors[col.name]}
                    </p>
                  )}
                </div>
              ) : col.type === "text" ? (
                <Textarea
                  value={formData[col.name] ?? ""}
                  onChange={(e) => handleChange(col.name, e.target.value)}
                  className="min-h-[80px]"
                />
              ) : col.type === "number" ? (
                <Input
                  type="number"
                  value={formData[col.name] ?? ""}
                  onChange={(e) =>
                    handleChange(
                      col.name,
                      e.target.value === "" ? "" : Number(e.target.value)
                    )
                  }
                />
              ) : col.type === "datetime" ? (
                <Input
                  type="datetime-local"
                  value={
                    formData[col.name]
                      ? formData[col.name].slice(0, 16)
                      : ""
                  }
                  onChange={(e) => handleChange(col.name, e.target.value)}
                />
              ) : (
                <Input
                  value={formData[col.name] ?? ""}
                  onChange={(e) => handleChange(col.name, e.target.value)}
                  readOnly={isEdit && col.is_primary_key}
                />
              )}
            </div>
          ))}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={saving || Object.keys(jsonErrors).length > 0}
          >
            {saving ? t("common.saving") : t("common.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// Delete Confirmation Dialog
// ---------------------------------------------------------------------------

function DeleteDialog({
  open,
  onOpenChange,
  onConfirm,
  deleting,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  onConfirm: () => void;
  deleting: boolean;
}) {
  const { t } = useTranslation();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("adminData.deleteConfirmTitle")}</DialogTitle>
          <DialogDescription>
            {t("adminData.deleteConfirmDesc")}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button
            variant="destructive"
            onClick={onConfirm}
            disabled={deleting}
          >
            {deleting ? t("common.deleting") : t("common.delete")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------

export default function AdminDataTable() {
  const { tableName } = useParams<{ tableName: string }>();
  const navigate = useNavigate();
  const { t } = useTranslation();

  const [records, setRecords] = useState<Record<string, any>[]>([]);
  const [columns, setColumns] = useState<ColumnSchema[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [sortBy, setSortBy] = useState("id");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");
  const [loading, setLoading] = useState(true);

  // Dialog states
  const [formOpen, setFormOpen] = useState(false);
  const [editRecord, setEditRecord] = useState<Record<string, any> | null>(
    null
  );
  const [saving, setSaving] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchRecords = useCallback(async () => {
    if (!tableName) return;
    setLoading(true);
    try {
      const res = await adminDataApi.listRecords(tableName, {
        search,
        sort_by: sortBy,
        sort_order: sortOrder,
        page,
        page_size: pageSize,
      });
      setRecords(res.data.records);
      setColumns(res.data.columns);
      setTotal(res.data.total);
    } finally {
      setLoading(false);
    }
  }, [tableName, search, sortBy, sortOrder, page, pageSize]);

  useEffect(() => {
    void fetchRecords();
  }, [fetchRecords]);

  const handleSearch = () => {
    setSearch(searchInput);
    setPage(1);
  };

  const handleSort = (colName: string) => {
    if (sortBy === colName) {
      setSortOrder((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(colName);
      setSortOrder("desc");
    }
    setPage(1);
  };

  const handleCreate = () => {
    setEditRecord(null);
    setFormOpen(true);
  };

  const handleEdit = (record: Record<string, any>) => {
    setEditRecord(record);
    setFormOpen(true);
  };

  const handleSave = async (data: Record<string, any>) => {
    if (!tableName) return;
    setSaving(true);
    try {
      if (editRecord) {
        await adminDataApi.updateRecord(tableName, editRecord.id, data);
      } else {
        await adminDataApi.createRecord(tableName, data);
      }
      setFormOpen(false);
      await fetchRecords();
    } catch (err: any) {
      alert(err?.response?.data?.detail || "Error saving record");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteClick = (id: string) => {
    setDeleteId(id);
    setDeleteOpen(true);
  };

  const handleDeleteConfirm = async () => {
    if (!tableName || !deleteId) return;
    setDeleting(true);
    try {
      await adminDataApi.deleteRecord(tableName, deleteId);
      setDeleteOpen(false);
      setDeleteId(null);
      await fetchRecords();
    } catch (err: any) {
      alert(err?.response?.data?.detail || "Error deleting record");
    } finally {
      setDeleting(false);
    }
  };

  // Pick which columns to show in the table
  const visibleColumns = columns.filter((c) => c.type !== "vector").slice(0, MAX_TABLE_COLS);
  const totalPages = Math.ceil(total / pageSize);

  if (loading && records.length === 0) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-10 w-full" />
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-12 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div className="p-6 space-y-4">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="icon" onClick={() => navigate("/admin/data")}>
          <ArrowLeft className="size-4" />
        </Button>
        <div>
          <h2 className="text-2xl font-bold">{tableName}</h2>
          <p className="text-sm text-muted-foreground">
            {total.toLocaleString()} {t("adminData.records")}
          </p>
        </div>
      </div>

      {/* Toolbar */}
      <div className="flex items-center gap-2 flex-wrap">
        <div className="flex items-center gap-1 flex-1 min-w-[200px] max-w-sm">
          <Input
            placeholder={t("adminData.searchPlaceholder")}
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          />
          <Button variant="outline" size="icon" onClick={handleSearch}>
            <Search className="size-4" />
          </Button>
        </div>
        <Select
          value={String(pageSize)}
          onValueChange={(v) => {
            setPageSize(Number(v));
            setPage(1);
          }}
        >
          <SelectTrigger className="w-[100px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {[10, 20, 50, 100].map((n) => (
              <SelectItem key={n} value={String(n)}>
                {n} / {t("adminData.page")}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button onClick={handleCreate}>
          <Plus className="size-4 mr-1" />
          {t("adminData.newRecord")}
        </Button>
      </div>

      {/* Data Table */}
      <div className="rounded-lg border overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              {visibleColumns.map((col) => (
                <TableHead
                  key={col.name}
                  className="cursor-pointer select-none whitespace-nowrap"
                  onClick={() => handleSort(col.name)}
                >
                  <span className="flex items-center gap-1">
                    {col.name}
                    {sortBy === col.name && (
                      <ArrowUpDown className="size-3" />
                    )}
                  </span>
                </TableHead>
              ))}
              <TableHead className="w-[100px]">{t("adminData.actions")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {records.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={visibleColumns.length + 1}
                  className="text-center text-muted-foreground py-8"
                >
                  {t("adminData.noRecords")}
                </TableCell>
              </TableRow>
            ) : (
              records.map((row, idx) => (
                <TableRow key={row.id ?? idx}>
                  {visibleColumns.map((col) => (
                    <TableCell
                      key={col.name}
                      className="max-w-[200px] truncate text-sm"
                      title={
                        typeof row[col.name] === "object"
                          ? JSON.stringify(row[col.name])
                          : String(row[col.name] ?? "")
                      }
                    >
                      {col.type === "boolean"
                        ? row[col.name]
                          ? "true"
                          : "false"
                        : truncate(row[col.name])}
                    </TableCell>
                  ))}
                  <TableCell>
                    <div className="flex items-center gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => handleEdit(row)}
                      >
                        <Pencil className="size-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => handleDeleteClick(row.id)}
                      >
                        <Trash2 className="size-3.5 text-destructive" />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between">
          <p className="text-sm text-muted-foreground">
            {t("adminData.pageInfo", {
              page,
              totalPages,
              total,
            })}
          </p>
          <div className="flex items-center gap-1">
            <Button
              variant="outline"
              size="icon"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              <ChevronLeft className="size-4" />
            </Button>
            <Button
              variant="outline"
              size="icon"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              <ChevronRight className="size-4" />
            </Button>
          </div>
        </div>
      )}

      {/* Form Dialog */}
      <RecordFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        columns={columns}
        record={editRecord}
        onSave={handleSave}
        saving={saving}
      />

      {/* Delete Dialog */}
      <DeleteDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        onConfirm={handleDeleteConfirm}
        deleting={deleting}
      />
    </div>
  );
}
