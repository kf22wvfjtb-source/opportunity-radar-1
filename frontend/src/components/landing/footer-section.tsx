import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Radar } from "lucide-react";
import { cn } from "@/lib/utils";

export default function FooterSection() {
  const { t, i18n } = useTranslation();

  const languages = [
    { code: "en", label: "English" },
    { code: "zh", label: "中文" },
  ];

  return (
    <footer className="border-t border-border bg-background">
      <div className="max-w-5xl mx-auto px-6 py-10">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-6">
          {/* Logo + copyright */}
          <div className="flex items-center gap-6">
            <Link to="/" className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-primary flex items-center justify-center">
                <Radar className="w-3.5 h-3.5 text-primary-foreground" />
              </div>
              <span className="text-sm font-semibold text-foreground">
                OpportunityRadar
              </span>
            </Link>
            <span className="text-xs text-muted-foreground">
              © {new Date().getFullYear()}
            </span>
          </div>

          {/* Links */}
          <div className="flex items-center gap-5 text-sm">
            <Link
              to="/login"
              className="text-muted-foreground hover:text-foreground transition-colors"
            >
              {t("landing.footer.login")}
            </Link>
            <Link
              to={`/register${window.location.search}`}
              className="text-muted-foreground hover:text-foreground transition-colors"
            >
              {t("landing.footer.register")}
            </Link>
          </div>

          {/* Language switcher */}
          <div className="flex items-center gap-1">
            {languages.map((lang) => (
              <button
                key={lang.code}
                onClick={() => i18n.changeLanguage(lang.code)}
                className={cn(
                  "px-2 py-1 text-xs rounded-md transition-colors",
                  i18n.language === lang.code
                    ? "text-foreground bg-accent"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {lang.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </footer>
  );
}
