import { Check, MonitorCog, Palette } from "lucide-react";
import { useState } from "react";
import { useTheme } from "../theme/ThemeProvider";
import { themes, type ThemeId } from "../theme/themes";

export default function ThemeSwitcher() {
  const { theme, setTheme } = useTheme();
  const [open, setOpen] = useState(false);

  const active = themes.find((item) => item.id === theme) ?? themes[0];

  function choose(next: ThemeId) {
    setTheme(next);
    setOpen(false);
  }

  return (
    <div className="theme-switcher">
      <button type="button" className="theme-switcher-trigger" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
        <Palette size={17} />
        <span className="theme-switcher-copy">
          <small>Tema</small>
          <strong>{active.name}</strong>
        </span>
        <MonitorCog size={16} />
      </button>

      {open && (
        <div className="theme-switcher-menu">
          <div className="theme-switcher-title">Görünüm seç</div>
          {themes.map((item) => (
            <button key={item.id} type="button" className={`theme-option ${theme === item.id ? "is-active" : ""}`} onClick={() => choose(item.id)}>
              <span className={`theme-preview theme-preview-${item.id}`}>
                <i />
                <i />
                <i />
              </span>
              <span>
                <strong>{item.name}</strong>
                <small>{item.description}</small>
              </span>
              {theme === item.id && <Check size={17} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
