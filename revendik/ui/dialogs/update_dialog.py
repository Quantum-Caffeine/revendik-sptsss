"""Dialogues de notification et de progression des mises à jour."""

import tkinter as tk
from tkinter import ttk
from typing import Callable

from revendik.updater import UpdateInfo
from revendik.ui.theme import Theme


class UpdateDialog(tk.Toplevel):
    """Fenêtre proposant d'installer une mise à jour disponible."""

    def __init__(
        self,
        parent: tk.Widget,
        update: UpdateInfo,
        on_update_now: Callable[[], None],
        on_open_release: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.update = update
        self.on_update_now = on_update_now
        self.on_open_release = on_open_release

        self.title("Mise à jour disponible")
        self.geometry("500x230")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)

        ttk.Label(
            body,
            text=f"Une nouvelle version {update.latest_version} est disponible "
            f"(vous utilisez {update.current_version}).",
            font=Theme.FONT_SUBTITLE,
            wraplength=460,
        ).pack(anchor="w")

        if update.asset is not None:
            detail = (
                "La mise à jour sera téléchargée et installée automatiquement. "
                "L'application redémarrera dans la nouvelle version."
            )
        else:
            detail = (
                "Aucun fichier de mise à jour n'est disponible pour cette release. "
                "Vous pouvez ouvrir la page de la release pour télécharger la nouvelle version."
            )
        ttk.Label(body, text=detail, wraplength=460).pack(anchor="w", pady=(10, 0))

        buttons = ttk.Frame(body)
        buttons.pack(side="bottom", fill="x", pady=(16, 0))
        ttk.Button(buttons, text="Plus tard", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(
            buttons,
            text="Ouvrir la page de la release",
            command=self._open_release,
        ).pack(side="right", padx=(6, 0))
        ttk.Button(
            buttons,
            text="Mettre à jour maintenant",
            style="Action.TButton",
            command=self._update_now,
        ).pack(side="right")

    def _update_now(self) -> None:
        self.destroy()
        self.on_update_now()

    def _open_release(self) -> None:
        self.destroy()
        self.on_open_release()


class UpdateProgressDialog(tk.Toplevel):
    """Fenêtre de progression pendant le téléchargement d'une mise à jour."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent)
        self.title("Mise à jour")
        self.geometry("420x150")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", lambda: None)

        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)

        ttk.Label(body, text="Téléchargement de la mise à jour…").pack(anchor="w")
        self.progress = ttk.Progressbar(body, mode="indeterminate", maximum=100)
        self.progress.pack(fill="x", pady=(10, 6))
        self.progress.start(12)
        self.lbl_detail = ttk.Label(body, text="Veuillez patienter…")
        self.lbl_detail.pack(anchor="w")

    def update_progress(self, downloaded: int, total: int) -> None:
        """Met à jour la barre de progression (appelé sur le thread Tk)."""
        if not self.winfo_exists():
            return
        if total and total > 0:
            if str(self.progress.cget("mode")) != "determinate":
                self.progress.stop()
                self.progress.configure(mode="determinate", maximum=total)
            self.progress["value"] = min(downloaded, total)
            self.lbl_detail.configure(
                text=f"{downloaded / 1_048_576:.1f} / {total / 1_048_576:.1f} Mo"
            )
        else:
            self.lbl_detail.configure(text=f"{downloaded / 1_048_576:.1f} Mo téléchargés")
