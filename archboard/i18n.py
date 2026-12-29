"""Bilingual Vietnamese / English translation catalog for ArchBoard."""

from __future__ import annotations

_CURRENT_LANG = "en"

TRANSLATIONS: dict[str, dict[str, str]] = {
    # App & Tabs
    "app.title": {"vi": "ArchBoard — Bảng Phác Thảo & Pin-Up Kiến Trúc", "en": "ArchBoard — Architectural Whiteboard & Pin-Up"},
    "tab.home": {"vi": "Trang chủ", "en": "Home"},
    "tab.new_board": {"vi": "Tạo Board mới", "en": "New Board"},
    "tab.untitled": {"vi": "Bảng chưa đặt tên", "en": "Untitled Board"},
    "new_board.title": {"vi": "Tạo Board mới", "en": "Create New Board"},
    "new_board.name_label": {"vi": "Tên Board", "en": "Board Name"},
    "new_board.storage_label": {"vi": "Vị trí lưu trữ", "en": "Storage Location"},
    "new_board.local_title": {"vi": "Local Board", "en": "Local Board"},
    "new_board.local_desc": {"vi": "Lưu trực tiếp trên máy tính", "en": "Saved locally on this PC"},
    "new_board.drive_title": {"vi": "Google Drive", "en": "Google Drive"},
    "new_board.drive_desc": {"vi": "Tự động đồng bộ 2 chiều lên Drive", "en": "2-way auto-sync to Drive"},
    "new_board.drive_signin_desc": {"vi": "Đăng nhập Google Drive để đồng bộ", "en": "Sign in to Google Drive to sync"},
    "new_board.folder_label": {"vi": "Thư mục Drive:", "en": "Drive Folder:"},
    "new_board.choose_folder": {"vi": "Chọn thư mục...", "en": "Choose Folder..."},
    "new_board.create_btn": {"vi": "Tạo Board", "en": "Create Board"},

    # Home Dashboard
    "home.welcome": {"vi": "Không gian làm việc ArchBoard", "en": "ArchBoard Workspace"},
    "home.subtitle": {"vi": "Bảng vẽ vô tận, pin-up ảnh & bản vẽ PDF kiến trúc, đồng bộ 2 chiều với Google Drive", "en": "Infinite canvas for architectural sketching, image & PDF pin-up, with 2-way Google Drive sync"},
    "home.new_local": {"vi": "+ Tạo Board mới (Local)", "en": "+ New Local Board"},
    "home.new_drive": {"vi": "+ Tạo Board trên Google Drive", "en": "+ New Google Drive Board"},
    "home.open_local": {"vi": "Mở thư mục Board / .wboard...", "en": "Open Board Folder / .wboard..."},
    "home.recent": {"vi": "Gần đây", "en": "Recent"},
    "home.local_boards": {"vi": "Bảng trên máy", "en": "Local Boards"},
    "home.google_drive": {"vi": "Google Drive", "en": "Google Drive"},
    "home.my_drive": {"vi": "Drive của tôi", "en": "My Drive"},
    "home.shared_with_me": {"vi": "Được chia sẻ với tôi", "en": "Shared with Me"},
    "home.default_folder": {"vi": "Thư mục ArchBoard", "en": "ArchBoard Folder"},
    "home.pinned_folders": {"vi": "Thư mục dự án đã ghim", "en": "Pinned Project Folders"},
    "home.connect_drive": {"vi": "Kết nối Google Drive", "en": "Connect Google Drive"},
    "home.disconnect_drive": {"vi": "Đăng xuất Drive", "en": "Sign Out Drive"},
    "home.drive_not_connected": {"vi": "Chưa kết nối Google Drive. Bạn vẫn có thể làm việc hoàn toàn offline hoặc bấm nút bên trên để kết nối.", "en": "Google Drive not connected. You can work offline or click above to connect."},
    "home.search_placeholder": {"vi": "Tìm kiếm Board hoặc thư mục...", "en": "Search boards or folders..."},
    "home.refresh": {"vi": "Làm mới", "en": "Refresh"},
    "home.new_folder": {"vi": "Thư mục mới", "en": "New Folder"},
    "home.pin_folder": {"vi": "Ghim thư mục này", "en": "Pin This Folder"},
    "home.open_board": {"vi": "Mở bảng", "en": "Open Board"},
    "home.no_recent": {"vi": "Chưa có Board nào gần đây. Hãy tạo Board mới hoặc mở từ máy / Google Drive.", "en": "No recent boards yet. Create a new board or open one from disk or Google Drive."},
    "home.source_local": {"vi": "Local", "en": "Local"},
    "home.source_drive": {"vi": "Google Drive", "en": "Google Drive"},
    "home.settings": {"vi": "Cài đặt", "en": "Settings"},

    # Tools
    "tool.select": {"vi": "Chọn (V)", "en": "Select (V)"},
    "tool.pan": {"vi": "Di chuyển bảng (H / Space)", "en": "Pan Canvas (H / Space)"},
    "tool.pen": {"vi": "Bút bi (P)", "en": "Pen (P)"},
    "tool.highlighter": {"vi": "Bút dạ quang (M)", "en": "Highlighter (M)"},
    "tool.pencil": {"vi": "Bút chì lực nhấn (B)", "en": "Pressure Pencil (B)"},
    "tool.eraser_stroke": {"vi": "Tẩy cả nét (E)", "en": "Stroke Eraser (E)"},
    "tool.eraser_partial": {"vi": "Tẩy từng phần (Shift+E)", "en": "Partial Eraser (Shift+E)"},
    "tool.ruler": {"vi": "Thước thẳng (R)", "en": "Ruler (R)"},
    "tool.sticky": {"vi": "Ghi chú dán (N)", "en": "Sticky Note (N)"},
    "tool.text": {"vi": "Văn bản (T)", "en": "Text Box (T)"},
    "tool.rect": {"vi": "Hình chữ nhật (U)", "en": "Rectangle (U)"},
    "tool.ellipse": {"vi": "Hình tròn / Elip (O)", "en": "Ellipse (O)"},
    "tool.line": {"vi": "Đường thẳng (L)", "en": "Line (L)"},
    "tool.arrow": {"vi": "Mũi tên / Connector (A)", "en": "Arrow / Connector (A)"},
    "tool.revcloud": {"vi": "Đám mây sửa đổi (C)", "en": "Revision Cloud (C)"},
    "tool.callout": {"vi": "Ghi chú chỉ dẫn Callout (K)", "en": "Leader Callout (K)"},
    "tool.frame": {"vi": "Khung trình bày Frame (F)", "en": "Presentation Frame (F)"},
    "tool.insert_image": {"vi": "Chèn Ảnh...", "en": "Insert Image..."},
    "tool.insert_pdf": {"vi": "Chèn PDF bản vẽ...", "en": "Insert PDF Drawing..."},

    # Contextual Bar & Actions
    "ctx.color": {"vi": "Màu", "en": "Color"},
    "ctx.fill": {"vi": "Nền", "en": "Fill"},
    "ctx.text_color": {"vi": "Màu chữ", "en": "Text Color"},
    "ctx.width": {"vi": "Độ dày", "en": "Width"},
    "ctx.opacity": {"vi": "Độ mờ", "en": "Opacity"},
    "ctx.font_size": {"vi": "Cỡ chữ", "en": "Font"},
    "ctx.lock": {"vi": "Khóa", "en": "Lock"},
    "ctx.unlock": {"vi": "Mở khóa", "en": "Unlock"},
    "ctx.crop": {"vi": "Cắt khung (Crop)", "en": "Crop"},
    "ctx.reset_crop": {"vi": "Bỏ cắt", "en": "Reset Crop"},
    "ctx.rotate_90": {"vi": "Xoay 90°", "en": "Rotate 90°"},
    "ctx.bring_front": {"vi": "Lên trên cùng", "en": "Bring to Front"},
    "ctx.send_back": {"vi": "Xuống dưới cùng", "en": "Send to Back"},
    "ctx.duplicate": {"vi": "Nhân bản", "en": "Duplicate"},
    "ctx.delete": {"vi": "Xóa", "en": "Delete"},
    "ctx.quick_align": {"vi": "Căn chỉnh nhanh", "en": "Quick Align"},
    "ctx.align_left": {"vi": "Căn lề trái + Giãn đều", "en": "Align Left + Even Space"},
    "ctx.align_center_x": {"vi": "Căn giữa dọc + Giãn đều", "en": "Vertical Centerline + Even Space"},
    "ctx.align_right": {"vi": "Căn lề phải + Giãn đều", "en": "Align Right + Even Space"},
    "ctx.align_top": {"vi": "Căn lề trên + Giãn đều", "en": "Align Top + Even Space"},
    "ctx.align_center_y": {"vi": "Căn giữa ngang + Giãn đều", "en": "Horizontal Centerline + Even Space"},
    "ctx.align_bottom": {"vi": "Căn lề dưới + Giãn đều", "en": "Align Bottom + Even Space"},
    "ctx.match_width": {"vi": "Đồng đều chiều rộng (giữ cỡ chữ)", "en": "Match Width (Keep Font Size)"},
    "ctx.text_align_left": {"vi": "Căn lề trái chữ", "en": "Align Text Left"},
    "ctx.text_align_center": {"vi": "Căn giữa chữ", "en": "Align Text Center"},
    "ctx.text_align_right": {"vi": "Căn lề phải chữ", "en": "Align Text Right"},
    "ctx.text_bold": {"vi": "In đậm (Bold)", "en": "Bold"},
    "ctx.text_underline": {"vi": "Gạch chân (Underline)", "en": "Underline"},
    "ctx.text_typewriter": {"vi": "Kiểu máy đánh chữ (Typewriter)", "en": "Typewriter Style"},
    "ctx.arrange_mindmap": {"vi": "Sắp xếp Mindmap", "en": "Arrange Mindmap"},
    "ctx.mindmap_lr": {"vi": "Trái → Phải (Mặc định)", "en": "Left → Right (Default)"},
    "ctx.mindmap_tb": {"vi": "Trên → Dưới", "en": "Top → Bottom"},
    "ctx.open_link": {"vi": "Mở liên kết", "en": "Open Link"},

    # Top Actions / Sync / View
    "action.undo": {"vi": "Hoàn tác (Ctrl+Z)", "en": "Undo (Ctrl+Z)"},
    "action.redo": {"vi": "Làm lại (Ctrl+Y)", "en": "Redo (Ctrl+Y)"},
    "action.save": {"vi": "Lưu & Đồng bộ (Ctrl+S)", "en": "Save & Sync (Ctrl+S)"},
    "action.save_to_drive": {"vi": "Lưu lên Google Drive...", "en": "Save to Google Drive..."},
    "action.export": {"vi": "Xuất file (Ctrl+E)", "en": "Export (Ctrl+E)"},
    "action.fit_all": {"vi": "Thu vừa toàn bảng", "en": "Fit All"},
    "action.zoom_100": {"vi": "100%", "en": "100%"},
    "action.minimap": {"vi": "Bản đồ & Frames", "en": "Minimap & Frames"},
    "action.bg_style": {"vi": "Nền bảng", "en": "Canvas Background"},
    "action.theme": {"vi": "Giao diện Sáng/Tối", "en": "Light/Dark Mode"},
    "action.language": {"vi": "Ngôn ngữ VI/EN", "en": "Language VI/EN"},

    # Background presets
    "bg.plain": {"vi": "Trắng trơn", "en": "Plain White"},
    "bg.plain_grey": {"vi": "Xám trơn (Plain Grey)", "en": "Plain Grey"},
    "bg.dot_grid": {"vi": "Lưới chấm bi (Dot Grid)", "en": "Dot Grid"},
    "bg.square_grid": {"vi": "Lưới ô vuông (Grid)", "en": "Square Grid"},
    "bg.warm_paper": {"vi": "Giấy phác thảo ấm", "en": "Warm Sketch Paper"},
    "bg.dark_blueprint": {"vi": "Nền tối Blueprint", "en": "Dark Blueprint"},

    # Sync Status
    "sync.local_only": {"vi": "Chế độ Local", "en": "Local Only"},
    "sync.saved_local": {"vi": "Đã lưu Local", "en": "Saved Locally"},
    "sync.syncing": {"vi": "Đang đồng bộ Drive...", "en": "Syncing with Drive..."},
    "sync.synced": {"vi": "Đã đồng bộ Drive", "en": "Synced to Drive"},
    "sync.pending": {"vi": "Chờ đồng bộ...", "en": "Pending sync..."},
    "sync.offline": {"vi": "Ngoại tuyến (đã lưu Local)", "en": "Offline (saved locally)"},
    "sync.conflict": {"vi": "Phát hiện xung đột!", "en": "Sync Conflict!"},
    "sync.error": {"vi": "Lỗi đồng bộ", "en": "Sync Error"},
    "sync.locked_by": {"vi": "Đang mở bởi {user} trên {machine}", "en": "Opened by {user} on {machine}"},

    # Minimap & Frames
    "panel.frames": {"vi": "Khung trình bày (Frames)", "en": "Presentation Frames"},
    "panel.minimap": {"vi": "Bản đồ thu nhỏ", "en": "Minimap"},
    "panel.add_frame_16_9": {"vi": "+ Frame 16:9", "en": "+ Frame 16:9"},
    "panel.add_frame_a3": {"vi": "+ Frame A3", "en": "+ Frame A3"},
    "panel.no_frames": {"vi": "Chưa có Frame. Dùng công cụ Frame (F) để tạo khu vực trình bày.", "en": "No frames yet. Use Frame tool (F) to group presentation areas."},

    # PDF Picker
    "pdf.picker_title": {"vi": "Chọn trang PDF để chèn lên bảng", "en": "Select PDF Pages to Pin on Board"},
    "pdf.select_all": {"vi": "Chọn tất cả", "en": "Select All"},
    "pdf.select_none": {"vi": "Bỏ chọn", "en": "Clear"},
    "pdf.layout_row": {"vi": "Xếp hàng ngang", "en": "Horizontal Row"},
    "pdf.layout_grid": {"vi": "Xếp dạng lưới", "en": "Grid Layout"},
    "pdf.lock_after": {"vi": "Khóa nền ngay sau khi chèn (để vẽ đè lên)", "en": "Lock immediately after placing (ready to markup)"},
    "pdf.insert_btn": {"vi": "Chèn trang đã chọn", "en": "Insert Selected Pages"},
    "pdf.page_label": {"vi": "Trang {n}", "en": "Page {n}"},

    # Export Dialog
    "export.title": {"vi": "Xuất Board / Frame", "en": "Export Board / Frames"},
    "export.format": {"vi": "Định dạng xuất", "en": "Export Format"},
    "export.fmt_pdf": {"vi": "Vector PDF (giữ nét gốc PDF + nét bút vector)", "en": "Vector PDF (preserves original PDF vector + ink)"},
    "export.fmt_png": {"vi": "Ảnh PNG độ phân giải cao", "en": "High-Resolution PNG Image"},
    "export.fmt_wboard": {"vi": "Gói 1 file .wboard (ZIP offline gửi đi)", "en": "Single-file .wboard Package (ZIP for sharing)"},
    "export.scope": {"vi": "Phạm vi xuất", "en": "Export Scope"},
    "export.scope_all": {"vi": "Toàn bộ bảng (All)", "en": "Entire Board (All)"},
    "export.scope_viewport": {"vi": "Vị trí khung nhìn hiện tại (Current Viewport)", "en": "Current Viewport"},
    "export.scope_frames": {"vi": "Theo các Frame (mỗi Frame = 1 trang PDF / ảnh)", "en": "Frames (1 Frame per PDF page / image)"},
    "export.scope_selection": {"vi": "Đối tượng đang chọn (Selection)", "en": "Current Selection"},
    "export.scale": {"vi": "Tỷ lệ ảnh PNG", "en": "PNG Resolution Scale"},
    "export.include_bg": {"vi": "Bao gồm màu/lưới nền bảng", "en": "Include canvas background & grid"},
    "export.export_btn": {"vi": "Xuất file...", "en": "Export..."},
    "export.success": {"vi": "Xuất file thành công:\n{path}", "en": "Export succeeded:\n{path}"},

    # Conflict Dialog
    "conflict.title": {"vi": "Phát hiện xung đột đồng bộ Google Drive", "en": "Google Drive Sync Conflict Detected"},
    "conflict.desc": {
        "vi": "Board này vừa được chỉnh sửa trên Google Drive từ một thiết bị/thành viên khác trong lúc bạn sửa offline.\nHãy chọn cách xử lý an toàn:",
        "en": "This board was modified on Google Drive by another device or teammate while you edited offline.\nChoose how to resolve safely:",
    },
    "conflict.merge": {"vi": "Gộp thông minh (Khuyên dùng) — Giữ tất cả nét vẽ, ghi chú & ảnh mới từ cả 2 bản", "en": "Smart Object Merge (Recommended) — Combine new strokes, notes & images from both"},
    "conflict.keep_local": {"vi": "Giữ bản trên máy này (lưu bản Drive thành Conflict Copy)", "en": "Keep Local Version (save Drive version as Conflict Copy)"},
    "conflict.keep_remote": {"vi": "Lấy bản mới trên Drive (lưu bản máy này thành Conflict Copy)", "en": "Use Drive Version (save local changes as Conflict Copy)"},

    # Settings & OAuth Wizard
    "settings.title": {"vi": "Cài đặt & Kết nối Google Drive", "en": "Settings & Google Drive Setup"},
    "settings.general": {"vi": "Giao diện & Chung", "en": "Appearance & General"},
    "settings.drive": {"vi": "Google Drive OAuth2", "en": "Google Drive OAuth2"},
    "settings.lang_label": {"vi": "Ngôn ngữ:", "en": "Language:"},
    "settings.theme_label": {"vi": "Chủ đề giao diện:", "en": "UI Theme:"},
    "settings.bg_label": {"vi": "Nền bảng mặc định:", "en": "Default Canvas Background:"},
    "settings.autosync": {"vi": "Tự động đồng bộ nền sau khi dừng thao tác (giây):", "en": "Auto-sync in background after idle (seconds):"},
    "settings.drive_root": {"vi": "Tên thư mục mặc định trên Google Drive:", "en": "Default folder name on Google Drive:"},
    "settings.oauth_status_ok": {"vi": "Đã tìm thấy cấu hình OAuth: {path}", "en": "OAuth configuration found: {path}"},
    "settings.oauth_status_missing": {"vi": "Chưa có file client_secret.json. Nhập file bên dưới hoặc làm theo hướng dẫn 3 bước để kết nối Google Drive.", "en": "No client_secret.json configured yet. Import one below or follow the 3-step guide to connect Google Drive."},
    "settings.import_secret": {"vi": "Nhập file client_secret.json...", "en": "Import client_secret.json..."},
    "settings.oauth_guide": {
        "vi": (
            "Hướng dẫn tạo file client_secret.json miễn phí (1 lần duy nhất):\n"
            "1. Mở console.cloud.google.com → Tạo project mới → Bật 'Google Drive API'.\n"
            "2. Vào APIs & Services → Credentials → Create Credentials → OAuth client ID → chọn 'Desktop app'.\n"
            "3. Tải file JSON về và nhấn nút 'Nhập file client_secret.json...' ở trên.\n"
            "(Mẹo cho team: đặt client_secret.json cạnh ArchBoard.exe hoặc trong thư mục assets/ khi build_exe.bat để mọi người đăng nhập 1 chạm.)"
        ),
        "en": (
            "How to create a free client_secret.json (one-time setup):\n"
            "1. Open console.cloud.google.com → Create a project → Enable 'Google Drive API'.\n"
            "2. Go to APIs & Services → Credentials → Create Credentials → OAuth client ID → choose 'Desktop app'.\n"
            "3. Download the JSON file and click 'Import client_secret.json...' above.\n"
            "(Team tip: place client_secret.json next to ArchBoard.exe or in assets/ during build_exe.bat for 1-click team sign-in.)"
        ),
    },
    "settings.auto_update": {"vi": "Tự động kiểm tra cập nhật khi mở app:", "en": "Check for updates on startup:"},
    "settings.version_label": {"vi": "Phiên bản ứng dụng:", "en": "App Version:"},
    "settings.check_updates": {"vi": "Kiểm tra cập nhật", "en": "Check for Updates"},
    "update.pill": {"vi": "Cập nhật {version}", "en": "Update {version}"},
    "update.pill_tooltip": {"vi": "Có bản ArchBoard mới — bấm để tải và cài đặt", "en": "New ArchBoard version available — click to update"},
    "update.title": {"vi": "Có bản cập nhật mới", "en": "Update Available"},
    "update.subtitle": {"vi": "Phiên bản ArchBoard mới hơn đã sẵn sàng để cài đặt.", "en": "A newer version of ArchBoard is ready to install."},
    "update.current": {"vi": "Phiên bản hiện tại:", "en": "Current Version:"},
    "update.latest": {"vi": "Phiên bản mới:", "en": "New Version:"},
    "update.size": {"vi": "Dung lượng tải:", "en": "Download Size:"},
    "update.notes_title": {"vi": "Có gì mới", "en": "What's New"},
    "update.data_safe": {
        "vi": "Toàn bộ bảng vẽ, cài đặt và tài khoản Google Drive của bạn được giữ nguyên 100%.",
        "en": "Your boards, settings, and Google Drive login are preserved 100%.",
    },
    "update.btn_install": {"vi": "Cập nhật & Khởi động lại", "en": "Update & Restart"},
    "update.btn_open_release": {"vi": "Mở trên GitHub", "en": "Open on GitHub"},
    "update.btn_later": {"vi": "Để sau", "en": "Later"},
    "update.btn_cancel": {"vi": "Hủy tải", "en": "Cancel Download"},
    "update.downloading": {"vi": "Đang tải bản cập nhật... {pct}% ({rec} / {tot})", "en": "Downloading update... {pct}% ({rec} / {tot})"},
    "update.verifying": {"vi": "Đang kiểm tra toàn vẹn SHA-256...", "en": "Verifying SHA-256 checksum..."},
    "update.restarting": {"vi": "Đang cài đặt bản mới và khởi động lại ArchBoard...", "en": "Installing update and restarting ArchBoard..."},
    "update.up_to_date_title": {"vi": "ArchBoard đã là bản mới nhất", "en": "ArchBoard is Up to Date"},
    "update.up_to_date_msg": {"vi": "Bạn đang dùng phiên bản mới nhất ({version}).", "en": "You are running the latest version ({version})."},
    "update.check_failed_msg": {"vi": "Không thể kiểm tra cập nhật lúc này:\n{error}", "en": "Could not check for updates right now:\n{error}"},
    "update.dev_mode_note": {
        "vi": "Đang chạy từ mã nguồn Python — bấm 'Mở trên GitHub' để tải ArchBoard.exe.",
        "en": "Running from Python source mode — open GitHub Releases to download ArchBoard.exe.",
    },
    "common.ok": {"vi": "Đồng ý", "en": "OK"},
    "common.cancel": {"vi": "Hủy", "en": "Cancel"},
    "common.close": {"vi": "Đóng", "en": "Close"},
    "common.save": {"vi": "Lưu", "en": "Save"},
    "common.error": {"vi": "Lỗi", "en": "Error"},
    "common.info": {"vi": "Thông báo", "en": "Information"},
}


def set_language(lang: str) -> None:
    global _CURRENT_LANG
    _CURRENT_LANG = "en" if lang == "en" else "vi"


def get_language() -> str:
    return _CURRENT_LANG


def tr(key: str, **kwargs: object) -> str:
    entry = TRANSLATIONS.get(key)
    if not entry:
        text = key
    else:
        text = entry.get(_CURRENT_LANG) or entry.get("en") or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
