"""Main application GUI orchestrator."""

import os
import platform
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Any, Optional, Tuple
from PIL import Image, ImageTk

from revendik import __version__
from revendik.config import AppConfig, PathManager, open_folder
from revendik.drafts import DraftManager
from revendik.pdf import PDFGenerator, detect_browser_info
from revendik.renderer import TemplateRenderer
from revendik.signatures import SignatureManager
from revendik.ui.dialogs.settings_dialog import SettingsDialog
from revendik.ui.dialogs.update_dialog import UpdateDialog, UpdateProgressDialog
from revendik.updater import (
    UpdateCheckResult,
    UpdateInfo,
    check_for_update,
    get_install_dir,
    is_frozen,
    is_git_checkout,
    launch_update_script,
    open_url,
    prepare_update,
    run_git_pull,
)
from revendik.ui.tabs.depot_tab import DepotTab
from revendik.ui.tabs.retrait_tab import RetraitTab
from revendik.ui.tabs.signatures_tab import SignaturesTab
from revendik.ui.theme import Theme, apply_theme


class RevendikApp:
    """Main application controller and top-level window manager."""

    def __init__(self, root: Optional[tk.Tk] = None) -> None:
        self.root = root or tk.Tk()
        self.root.title("Revendik-SPTSSS - Gestion des Griefs")

        # Responsive geometry adapting to standard screens
        self.root.geometry("740x820")
        self.root.minsize(620, 520)

        # Core services
        self.paths = PathManager()

        # Window icon (platform-specific: .ico on Windows, PNG via iconphoto elsewhere)
        self._apply_window_icon()

        self.config = AppConfig.load(self.paths.config_file)
        self.renderer = TemplateRenderer(self.paths)
        self.pdf_gen = PDFGenerator()
        self.sig_manager = SignatureManager(self.paths)
        self.draft_manager = DraftManager(self.paths)

        self._ui_events: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
        self._ui_poll_after_id: Optional[str] = None

        # Apply styling
        self.style = apply_theme(self.root)

        # Build UI (Footer packed first so it stays anchored to bottom)
        self._build_menu()
        self._build_footer()
        self._build_main_notebook()

        self.set_status("Application prête. Bienvenue sur Revendik-SPTSSS.")
        self._schedule_ui_poll()

    def _apply_window_icon(self) -> None:
        """Apply the window icon with a fallback that works on Linux and macOS."""
        images_dir = self.paths.get_path("images")
        ico_path = os.path.join(images_dir, "app_icon.ico")
        png_path = os.path.join(images_dir, "app_icon.png")

        if platform.system() == "Windows" and os.path.exists(ico_path):
            try:
                self.root.iconbitmap(ico_path)
                return
            except Exception:
                pass

        for candidate in (png_path, ico_path):
            if not os.path.exists(candidate):
                continue
            try:
                icon = ImageTk.PhotoImage(Image.open(candidate))
                self._icon_photo = icon
                self.root.iconphoto(True, icon)
                return
            except Exception:
                continue

    def _schedule_ui_poll(self) -> None:
        """Schedule the main-thread event pump used by background workers."""
        try:
            self._ui_poll_after_id = self.root.after(80, self._poll_ui_events)
        except Exception:
            self._ui_poll_after_id = None

    def _poll_ui_events(self) -> None:
        """Drain background worker events on the Tk main thread."""
        self._ui_poll_after_id = None
        while True:
            try:
                event, payload = self._ui_events.get_nowait()
            except queue.Empty:
                break
            try:
                self._dispatch_ui_event(event, payload)
            except Exception:
                pass
        self._schedule_ui_poll()

    def _dispatch_ui_event(self, event: str, payload: Any) -> None:
        if event == "update_result":
            result, manual = payload
            self._handle_update_result(result, manual)
        elif event == "update_progress":
            progress, downloaded, total = payload
            progress.update_progress(downloaded, total)
        elif event == "update_ready":
            self._on_update_ready(payload)
        elif event == "update_error":
            progress, message = payload
            self._on_update_error(progress, message)
        elif event == "git_pull_done":
            ok, output, release_url = payload
            self._on_git_pull_done(ok, output, release_url)

    def _post_ui_event(self, event: str, payload: Any) -> None:
        """Thread-safe notification to the Tk main thread."""
        self._ui_events.put((event, payload))

    def set_status(self, message: str) -> None:
        """Update bottom status bar message."""
        if hasattr(self, "lbl_status") and self.lbl_status:
            self.lbl_status.config(text=message)

    def _build_menu(self) -> None:
        self.menu_bar = tk.Menu(self.root)

        # Menu Fichier
        file_menu = tk.Menu(self.menu_bar, tearoff=0)
        file_menu.add_command(
            label="Nouveau Dépôt",
            accelerator="Ctrl+N",
            command=lambda: (self.notebook.select(0), self.tab_depot.reset_form()),
        )
        file_menu.add_command(
            label="Nouveau Retrait",
            command=lambda: (self.notebook.select(1), self.tab_retrait.reset_form()),
        )
        file_menu.add_separator()
        file_menu.add_command(
            label="Ouvrir dossier des griefs exportés",
            command=lambda: open_folder(self.paths.get_path("exports_griefs")),
        )
        file_menu.add_command(
            label="Ouvrir dossier des retraits exportés",
            command=lambda: open_folder(self.paths.get_path("exports_retraits")),
        )
        file_menu.add_command(
            label="Ouvrir dossier des sauvegardes / brouillons",
            command=lambda: open_folder(self.paths.get_path("sauvegardes")),
        )
        file_menu.add_separator()
        file_menu.add_command(label="Quitter", command=self.root.quit)
        self.menu_bar.add_cascade(label="Fichier", menu=file_menu)

        # Menu Brouillons Récents
        self.drafts_menu = tk.Menu(self.menu_bar, tearoff=0, postcommand=self._populate_recent_drafts)
        self.menu_bar.add_cascade(label="Brouillons", menu=self.drafts_menu)

        # Menu Outils
        tools_menu = tk.Menu(self.menu_bar, tearoff=0)
        tools_menu.add_command(label="Préférences...", command=self.open_settings)
        tools_menu.add_command(label="Vérifier le moteur PDF...", command=self.check_browser)
        self.menu_bar.add_cascade(label="Outils", menu=tools_menu)

        # Menu Aide
        help_menu = tk.Menu(self.menu_bar, tearoff=0)
        help_menu.add_command(label="À propos de Revendik-SPTSSS", command=self.show_about)
        self.menu_bar.add_cascade(label="Aide", menu=help_menu)

        self.root.config(menu=self.menu_bar)

    def _populate_recent_drafts(self) -> None:
        """Dynamically populate recent drafts in menu."""
        self.drafts_menu.delete(0, tk.END)
        recents = self.draft_manager.list_recent_drafts(limit=10)
        if not recents:
            self.drafts_menu.add_command(label="Aucun brouillon récent", state="disabled")
            return

        for item in recents:
            label = f"[{item['kind']}] {item['filename']} ({item['date_str']})"
            filepath = item["path"]
            kind = item["kind"]

            def _open(fp=filepath, k=kind):
                if k == "Retrait":
                    self.notebook.select(1)
                    self.tab_retrait.load_draft(fp)
                else:
                    self.notebook.select(0)
                    self.tab_depot.load_draft(fp)

            self.drafts_menu.add_command(label=label, command=_open)

    def _build_main_notebook(self) -> None:
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(expand=True, fill="both", padx=8, pady=(6, 2))

        # Tab 1: Dépôt
        self.tab_depot = DepotTab(
            self.notebook,
            paths=self.paths,
            config=self.config,
            renderer=self.renderer,
            pdf_gen=self.pdf_gen,
            sig_manager=self.sig_manager,
            draft_manager=self.draft_manager,
            set_status=self.set_status,
        )
        self.notebook.add(self.tab_depot, text=" 📝 Nouveau Dépôt ")

        # Tab 2: Retrait
        self.tab_retrait = RetraitTab(
            self.notebook,
            paths=self.paths,
            config=self.config,
            renderer=self.renderer,
            pdf_gen=self.pdf_gen,
            sig_manager=self.sig_manager,
            draft_manager=self.draft_manager,
            set_status=self.set_status,
        )
        self.notebook.add(self.tab_retrait, text=" ↩️ Retrait de Griefs ")

        # Tab 3: Signatures
        self.tab_sig = SignaturesTab(
            self.notebook,
            paths=self.paths,
            config=self.config,
            sig_manager=self.sig_manager,
            on_signatures_changed=self.on_signatures_changed,
            set_status=self.set_status,
        )
        self.notebook.add(self.tab_sig, text=" ✍️ Gestion des Signatures ")

    def _build_footer(self) -> None:
        footer = ttk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=8, pady=(0, 4))

        # Status Bar
        self.lbl_status = tk.Label(
            footer,
            text="",
            anchor="w",
            font=Theme.FONT_SMALL,
            fg="#64748b",
            bg="#f1f5f9",
            relief="sunken",
            padx=8,
            pady=3,
        )
        self.lbl_status.pack(side="bottom", fill="x", pady=(2, 0))

        # Revendik Logo
        logo_path = os.path.join(self.paths.get_path("images"), "logo_revendik.jpg")
        if not os.path.exists(logo_path):
            logo_path = os.path.join(self.paths.get_path("images"), "logo_revendik.png")

        if os.path.exists(logo_path):
            try:
                img_logo = Image.open(logo_path)
                w_base = 180
                w_percent = w_base / float(img_logo.size[0])
                h_size = int(float(img_logo.size[1]) * float(w_percent))
                img_resized = img_logo.resize((w_base, h_size), Image.Resampling.LANCZOS)
                self.logo_tk = ImageTk.PhotoImage(img_resized)
                lbl_logo = ttk.Label(footer, image=self.logo_tk)
                lbl_logo.pack(side="right", padx=4, pady=2)
            except Exception:
                pass

    def on_signatures_changed(self) -> None:
        """Notify child tabs when signatures are modified."""
        self.tab_depot.update_signatures_list()
        self.tab_retrait.update_signatures_list()

    def open_settings(self) -> None:
        """Open Preferences dialog."""
        SettingsDialog(
            self.root,
            paths=self.paths,
            config=self.config,
            sig_manager=self.sig_manager,
            on_save_callback=self._on_settings_saved,
            on_check_updates=self.check_updates_now,
        )

    def _on_settings_saved(self) -> None:
        """Called when settings dialog saves."""
        self.on_signatures_changed()
        self.set_status("Préférences enregistrées.")

    def check_browser(self) -> None:
        """Diagnostic check for PDF rendering browser."""
        found, info = detect_browser_info()
        if found:
            messagebox.showinfo(
                "Moteur PDF Opérationnel",
                f"Navigateur détecté avec succès :\n\n{info}\n\nLa génération de fichiers PDF est pleinement opérationnelle.",
            )
        else:
            messagebox.showwarning(
                "Aucun Navigateur Détecté",
                "Aucun navigateur Chromium/Edge n'a été trouvé.\n\n"
                "Pour générer des PDF, veuillez installer Google Chrome ou Microsoft Edge.",
            )

    def show_about(self) -> None:
        """Display about dialog."""
        messagebox.showinfo(
            "À propos de Revendik-SPTSSS",
            f"Revendik-SPTSSS v{__version__}\n"
            "Application de dépôt et de retrait de griefs pour le SPTSSS.\n\n"
            "Développé pour les professionnelles et professionnels du milieu de la santé et des services sociaux.\n\n"
            "Architecture modulaire refactorisée.",
        )

    def run(self) -> None:
        """Start GUI main event loop."""
        self.root.after(300, self._schedule_startup_update_check)
        self.root.mainloop()

    def _schedule_startup_update_check(self) -> None:
        """Check for updates shortly after the window appears (if enabled)."""
        if not getattr(self.config, "verifier_mises_a_jour", True):
            return
        self._check_updates_async(manual=False)

    def _check_updates_async(self, manual: bool = False) -> None:
        """Run the GitHub update check in a background thread."""
        def worker() -> None:
            try:
                result = check_for_update()
            except Exception as exc:  # pragma: no cover - garde-fou
                result = UpdateCheckResult(
                    status="error", current_version=__version__, error=str(exc)
                )
            self._post_ui_event("update_result", (result, manual))

        threading.Thread(target=worker, daemon=True, name="verification-maj").start()

    def check_updates_now(self) -> None:
        """Manual update check triggered from Preferences."""
        self._check_updates_async(manual=True)

    def _handle_update_result(self, result: UpdateCheckResult, manual: bool) -> None:
        if result.status == "update_available" and result.update is not None:
            self._prompt_update(result.update)
            return
        if not manual:
            return
        if result.status == "up_to_date":
            messagebox.showinfo(
                "Mises à jour",
                f"Vous utilisez déjà la version la plus récente (v{result.current_version}).",
            )
        else:
            messagebox.showwarning(
                "Mises à jour",
                "Impossible de vérifier les mises à jour pour le moment.\n\n"
                "Vérifiez votre connexion Internet et réessayez.",
            )

    def _prompt_update(self, update: UpdateInfo) -> None:
        UpdateDialog(
            self.root,
            update=update,
            on_update_now=lambda: self._start_update_install(update),
            on_open_release=lambda: open_url(update.release.html_url),
        )

    def _start_update_install(self, update: UpdateInfo) -> None:
        if is_frozen() and platform.system() in ("Windows", "Linux"):
            if update.asset is None:
                messagebox.showinfo(
                    "Mise à jour",
                    "Aucun fichier de mise à jour n'est disponible pour cette release.\n\n"
                    "La page de la release va s'ouvrir dans votre navigateur.",
                )
                open_url(update.release.html_url)
                return
            self._install_frozen_update(update)
        else:
            self._update_from_sources(update)

    def _install_frozen_update(self, update: UpdateInfo) -> None:
        """Download the release archive and schedule the helper script (frozen exe)."""
        progress = UpdateProgressDialog(self.root)
        install_dir = get_install_dir(self.paths.base_dir)

        def on_progress(downloaded: int, total: int) -> None:
            self._post_ui_event("update_progress", (progress, downloaded, total))

        def worker() -> None:
            try:
                script_path = prepare_update(
                    update, install_dir, progress_callback=on_progress
                )
                launch_update_script(script_path)
            except Exception as exc:
                self._post_ui_event("update_error", (progress, str(exc)))
                return
            self._post_ui_event("update_ready", progress)

        threading.Thread(target=worker, daemon=True, name="installation-maj").start()

    def _on_update_ready(self, progress: UpdateProgressDialog) -> None:
        progress.destroy()
        messagebox.showinfo(
            "Mise à jour prête",
            "La mise à jour a été téléchargée et va être installée.\n\n"
            "L'application va se fermer et redémarrer automatiquement dans la nouvelle version.",
        )
        self.root.destroy()

    def _on_update_error(self, progress: UpdateProgressDialog, message: str) -> None:
        progress.destroy()
        messagebox.showerror(
            "Échec de la mise à jour",
            f"Impossible d'installer la mise à jour :\n\n{message}\n\n"
            "Vous pouvez télécharger la nouvelle version depuis la page GitHub de la release.",
        )

    def _update_from_sources(self, update: UpdateInfo) -> None:
        """Update a Python-source installation (git pull) or open the release page."""
        base_dir = self.paths.base_dir
        if is_git_checkout(base_dir):
            self.set_status("Mise à jour via git pull…")

            def worker() -> None:
                try:
                    ok, output = run_git_pull(base_dir)
                except Exception as exc:  # pragma: no cover - garde-fou
                    ok, output = False, str(exc)
                self._post_ui_event("git_pull_done", (ok, output, update.release.html_url))

            threading.Thread(target=worker, daemon=True, name="git-pull").start()
            return
        messagebox.showinfo(
            "Mise à jour",
            "Cette installation utilise les sources Python.\n\n"
            "La page GitHub de la release va s'ouvrir pour télécharger la nouvelle version.",
        )
        open_url(update.release.html_url)

    def _on_git_pull_done(self, ok: bool, output: str, release_url: str = "") -> None:
        if ok:
            messagebox.showinfo(
                "Mise à jour",
                "La mise à jour a été récupérée avec git pull.\n\n"
                "Redémarrez l'application pour utiliser la nouvelle version.",
            )
            self.set_status("Mise à jour récupérée. Redémarrez l'application.")
        else:
            self.set_status("Échec de la mise à jour via git pull.")
            open_page = messagebox.askyesno(
                "Mise à jour",
                "La mise à jour automatique via git pull a échoué :\n\n"
                f"{output}\n\n"
                "Voulez-vous ouvrir la page GitHub de la release pour la télécharger manuellement ?",
            )
            if open_page and release_url:
                open_url(release_url)
