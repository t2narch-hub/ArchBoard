import React, { useEffect, useRef, useState } from 'react';
import {
  AlignCenter,
  AlignHorizontalJustifyCenter,
  AlignLeft,
  AlignRight,
  ArrowDownToLine,
  ArrowUpRight,
  ArrowUpToLine,
  Bold,
  Check,
  ChevronDown,
  ChevronUp,
  Circle,
  Cloud,
  CloudUpload,
  Copy,
  Download,
  Eraser,
  ExternalLink,
  Frame,
  GitBranch,
  Hand,
  HardDrive,
  Highlighter,
  ImagePlus,
  Lock,
  MessageSquare,
  Minus,
  MousePointer2,
  PenTool,
  Plus,
  Redo2,
  RefreshCw,
  Save,
  Search,
  Shrink,
  Square,
  StickyNote,
  Trash2,
  Type,
  Underline,
  Undo2,
  Unlock,
  X,
} from 'lucide-react';

const TypewriterIcon: React.FC<{ size?: number }> = ({ size = 16 }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2.15"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <polyline points="5.5 8.2 5.5 5.2 18.5 5.2 18.5 8.2" />
    <line x1="12" y1="5.2" x2="12" y2="18.8" />
    <line x1="8.6" y1="18.8" x2="15.4" y2="18.8" />
  </svg>
);
import {
  BoardItem,
  CANVAS_BACKGROUNDS,
  INK_PALETTE,
  STICKY_NOTE_COLORS,
  SyncStatus,
  TextAlignMode,
  ToolId,
} from '../types/board';
import { extractUrls, normalizeUrl, resolveTextAlign } from '../core/geometry';

// ------------------------------------------------------------------
// Bottom Floating Material 3 Toolbar
// ------------------------------------------------------------------

interface BottomToolbarProps {
  tool: ToolId;
  onToolChange: (t: ToolId) => void;
  strokeColor: string;
  onStrokeColorChange: (hex: string) => void;
  strokeWidth: number;
  onStrokeWidthChange: (w: number) => void;
  onInsertImages: (files: FileList) => void;
}

export const BottomToolbar: React.FC<BottomToolbarProps> = ({
  tool,
  onToolChange,
  strokeColor,
  onStrokeColorChange,
  strokeWidth,
  onStrokeWidthChange,
  onInsertImages,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const showInkPopover =
    tool === 'pen' ||
    tool === 'highlighter' ||
    tool === 'rect' ||
    tool === 'ellipse' ||
    tool === 'line' ||
    tool === 'arrow';

  const tools: Array<{ id: ToolId; label: string; icon: React.ReactNode; dividerBefore?: boolean }> = [
    { id: 'select', label: 'Select (V)', icon: <MousePointer2 size={18} /> },
    { id: 'pan', label: 'Pan / Hand (H or Space)', icon: <Hand size={18} /> },
    { id: 'pen', label: 'Pen (P)', icon: <PenTool size={18} />, dividerBefore: true },
    { id: 'highlighter', label: 'Highlighter (M)', icon: <Highlighter size={18} /> },
    { id: 'eraser', label: 'Stroke Eraser (E)', icon: <Eraser size={18} /> },
    { id: 'sticky', label: 'Sticky Note (S)', icon: <StickyNote size={18} />, dividerBefore: true },
    { id: 'text', label: 'Text Box (T)', icon: <Type size={18} /> },
    { id: 'rect', label: 'Rectangle (R)', icon: <Square size={18} /> },
    { id: 'ellipse', label: 'Ellipse (O)', icon: <Circle size={18} /> },
    { id: 'arrow', label: 'Arrow (A)', icon: <ArrowUpRight size={18} /> },
    { id: 'connector', label: 'Mindmap Connector (C)', icon: <GitBranch size={18} /> },
    { id: 'callout', label: 'Callout Comment (K)', icon: <MessageSquare size={18} />, dividerBefore: true },
    { id: 'revcloud', label: 'Revision Cloud (U)', icon: <Cloud size={18} /> },
    { id: 'frame', label: 'Frame (F)', icon: <Frame size={18} /> },
  ];

  return (
    <div className="bottom-toolbar-wrap">
      {showInkPopover && (
        <div className="floating-pill ink-popover">
          {INK_PALETTE.map((hex) => (
            <button
              key={hex}
              className={`swatch-dot ${strokeColor === hex ? 'active' : ''}`}
              style={{ backgroundColor: hex }}
              title={hex}
              onClick={() => onStrokeColorChange(hex)}
            />
          ))}
          <div className="pill-divider" />
          {[2, 4, 7].map((w) => (
            <button
              key={w}
              className={`tool-btn ${strokeWidth === w ? 'active' : ''}`}
              style={{ width: 30, height: 30 }}
              title={`Stroke width ${w}px`}
              onClick={() => onStrokeWidthChange(w)}
            >
              <span
                style={{
                  width: w + 4,
                  height: w + 4,
                  borderRadius: '50%',
                  background: 'currentColor',
                  display: 'block',
                }}
              />
            </button>
          ))}
        </div>
      )}

      <div className="floating-pill bottom-toolbar" role="toolbar" aria-label="Drawing Tools">
        {tools.map((t) => (
          <React.Fragment key={t.id}>
            {t.dividerBefore && <div className="pill-divider" />}
            <button
              id={`tool-${t.id}`}
              className={`tool-btn ${tool === t.id ? 'active' : ''}`}
              title={t.label}
              onClick={() => onToolChange(t.id)}
            >
              {t.icon}
            </button>
          </React.Fragment>
        ))}

        <div className="pill-divider" />
        <button
          id="tool-insert-image"
          className="tool-btn"
          title="Insert Image (or Ctrl+V to paste screenshot)"
          onClick={() => fileInputRef.current?.click()}
        >
          <ImagePlus size={18} />
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          multiple
          style={{ display: 'none' }}
          onChange={(e) => {
            if (e.target.files?.length) onInsertImages(e.target.files);
            e.target.value = '';
          }}
        />
      </div>
    </div>
  );
};

// ------------------------------------------------------------------
// Top Floating Context Selection Bar
// ------------------------------------------------------------------

const TEXT_COLOR_PALETTE = [
  '#0F172A',
  '#334155',
  '#64748B',
  '#E2E8F0',
  '#FFFFFF',
  '#DC2626',
  '#EA580C',
  '#D97706',
  '#16A34A',
  '#0D9488',
  '#2563EB',
  '#4F46E5',
  '#7C3AED',
  '#DB2777',
  '#0284C7',
];

function safeHexInput(val: string, fallback = '#0F172A'): string {
  return /^#[0-9a-fA-F]{6}$/.test(val) ? val : fallback;
}

interface ContextBarProps {
  selectedItems: BoardItem[];
  inlineStyleState?: { bold: boolean; underline: boolean; typewriter: boolean } | null;
  onChangeColor: (hex: string) => void;
  onChangeFill: (hex: string) => void;
  onChangeTextColor: (hex: string) => void;
  onChangeFontSize: (size: number) => void;
  onToggleTextStyle: (style: 'bold' | 'underline' | 'typewriter') => void;
  onChangeTextAlign: (align: TextAlignMode) => void;
  onFitFrameToText: () => void;
  onChangeOpacity: (op: number) => void;
  onToggleLock: () => void;
  onDuplicate: () => void;
  onBringToFront: () => void;
  onSendToBack: () => void;
  onDelete: () => void;
  onQuickAlign: (mode: 'left' | 'center_x' | 'right' | 'top' | 'center_y' | 'bottom' | 'match_width') => void;
  hasMindmapConnections: boolean;
  onArrangeMindmap: (direction: 'lr' | 'tb') => void;
}

export const ContextBar: React.FC<ContextBarProps> = ({
  selectedItems,
  inlineStyleState,
  onChangeColor,
  onChangeFill,
  onChangeTextColor,
  onChangeFontSize,
  onToggleTextStyle,
  onChangeTextAlign,
  onFitFrameToText,
  onChangeOpacity,
  onToggleLock,
  onDuplicate,
  onBringToFront,
  onSendToBack,
  onDelete,
  onQuickAlign,
  hasMindmapConnections,
  onArrangeMindmap,
}) => {
  const [openMenu, setOpenMenu] = useState<'color' | 'fill' | 'textColor' | 'align' | 'mindmap' | null>(null);

  useEffect(() => {
    setOpenMenu(null);
  }, [selectedItems.length]);

  if (!selectedItems.length) return null;

  const first = selectedItems[0];
  const kinds = new Set(selectedItems.map((i) => i.kind));
  const hasStrokeColor = ['stroke', 'shape', 'connector', 'revcloud', 'callout', 'frame'].some((k) =>
    kinds.has(k as BoardItem['kind']),
  );
  const hasFill = ['shape', 'revcloud', 'callout', 'sticky', 'frame'].some((k) => kinds.has(k as BoardItem['kind']));
  const textItems = selectedItems.filter(
    (i) =>
      i.kind === 'text' ||
      i.kind === 'sticky' ||
      i.kind === 'callout' ||
      (i.kind === 'shape' && ['rect', 'ellipse'].includes(String(i.data.shape_type ?? 'rect'))),
  );
  const hasText = textItems.length > 0;
  const canFitToText = textItems.some(
    (i) => (i.kind === 'text' || i.kind === 'shape') && String(i.data.text ?? '').trim().length > 0,
  );
  const firstUrls = selectedItems.length === 1 ? extractUrls(String(first.data.text ?? '')) : [];
  const curFontSize = hasText
    ? Number(textItems[0].data.font_size ?? (textItems[0].kind === 'text' ? 18 : 14))
    : 16;
  const curBold = inlineStyleState ? inlineStyleState.bold : hasText ? Boolean(textItems[0].data.bold) : false;
  const curUnderline = inlineStyleState
    ? inlineStyleState.underline
    : hasText
      ? Boolean(textItems[0].data.underline)
      : false;
  const curTypewriter = inlineStyleState
    ? inlineStyleState.typewriter
    : hasText
      ? Boolean(textItems[0].data.typewriter)
      : false;
  const curAlign = hasText ? resolveTextAlign(textItems[0]) : 'left';
  const curTextColor = hasText
    ? String(
        textItems[0].kind === 'text'
          ? (textItems[0].data.color ?? '#0F172A')
          : (textItems[0].data.text_color ?? '#0F172A'),
      )
    : '#0F172A';
  const allLocked = selectedItems.every((i) => i.locked);
  const curColor = String(
    first.data.stroke_color ?? first.data.border_color ?? first.data.color ?? '#1E293B',
  );
  const curFill = String(first.data.bg_color ?? first.data.fill_color ?? 'transparent');
  const fillSwatches = ['transparent', '#FFFFFF', ...STICKY_NOTE_COLORS.map(([bg]) => bg), '#1E293B'];

  return (
    <div className="context-bar-wrap">
      <div className="floating-pill" onClick={(e) => e.stopPropagation()}>
        {hasStrokeColor && (
          <div className="dropdown-anchor">
            <button
              className="color-pill-btn"
              onClick={() => setOpenMenu(openMenu === 'color' ? null : 'color')}
              title="Stroke / Border Color"
            >
              <span className="swatch-mini" style={{ backgroundColor: curColor }} />
              <span>Color</span>
            </button>
            {openMenu === 'color' && (
              <div className="popover-menu">
                <div className="popover-swatches">
                  {INK_PALETTE.map((hex) => (
                    <button
                      key={hex}
                      className={`swatch-dot ${curColor.toLowerCase() === hex.toLowerCase() ? 'active' : ''}`}
                      style={{ backgroundColor: hex }}
                      title={hex}
                      onClick={() => {
                        onChangeColor(hex);
                        setOpenMenu(null);
                      }}
                    />
                  ))}
                </div>
                <label className="popover-custom-color">
                  <input
                    type="color"
                    value={safeHexInput(curColor, '#1E293B')}
                    onChange={(e) => onChangeColor(e.target.value)}
                  />
                  <span>Custom color…</span>
                </label>
              </div>
            )}
          </div>
        )}

        {hasFill && (
          <div className="dropdown-anchor">
            <button
              className="color-pill-btn"
              onClick={() => setOpenMenu(openMenu === 'fill' ? null : 'fill')}
              title="Fill Color"
            >
              <span
                className="swatch-mini"
                style={{
                  background:
                    curFill === 'transparent'
                      ? 'linear-gradient(135deg, #fff 45%, #dc2626 50%, #fff 55%)'
                      : curFill,
                }}
              />
              <span>Fill</span>
            </button>
            {openMenu === 'fill' && (
              <div className="popover-menu">
                <div className="popover-swatches">
                  {fillSwatches.map((hex) => (
                    <button
                      key={hex}
                      className={`swatch-dot ${curFill.toLowerCase() === hex.toLowerCase() ? 'active' : ''}`}
                      style={{
                        background:
                          hex === 'transparent'
                            ? 'linear-gradient(135deg, #fff 45%, #dc2626 50%, #fff 55%)'
                            : hex,
                      }}
                      title={hex}
                      onClick={() => {
                        onChangeFill(hex);
                        setOpenMenu(null);
                      }}
                    />
                  ))}
                </div>
                <label className="popover-custom-color">
                  <input
                    type="color"
                    value={safeHexInput(curFill, '#FFFFFF')}
                    onChange={(e) => onChangeFill(e.target.value)}
                  />
                  <span>Custom fill…</span>
                </label>
              </div>
            )}
          </div>
        )}

        {hasText && (
          <>
            <div className="dropdown-anchor">
              <button
                className="color-pill-btn"
                onClick={() => setOpenMenu(openMenu === 'textColor' ? null : 'textColor')}
                title="Text Color"
              >
                <span className="text-color-badge">
                  <span>A</span>
                  <span className="text-color-bar" style={{ backgroundColor: curTextColor }} />
                </span>
                <span>Text</span>
              </button>
              {openMenu === 'textColor' && (
                <div className="popover-menu">
                  <div className="popover-swatches">
                    {TEXT_COLOR_PALETTE.map((hex) => (
                      <button
                        key={hex}
                        className={`swatch-dot ${curTextColor.toLowerCase() === hex.toLowerCase() ? 'active' : ''}`}
                        style={{ backgroundColor: hex }}
                        title={hex}
                        onClick={() => {
                          onChangeTextColor(hex);
                          setOpenMenu(null);
                        }}
                      />
                    ))}
                  </div>
                  <label className="popover-custom-color">
                    <input
                      type="color"
                      value={safeHexInput(curTextColor, '#0F172A')}
                      onChange={(e) => onChangeTextColor(e.target.value)}
                    />
                    <span>Custom text color…</span>
                  </label>
                </div>
              )}
            </div>
            <div className="stepper-pill" title="Font Size">
              <button onClick={() => onChangeFontSize(Math.max(8, curFontSize - 2))}>
                <Minus size={13} />
              </button>
              <span>{curFontSize}</span>
              <button onClick={() => onChangeFontSize(Math.min(96, curFontSize + 2))}>
                <Plus size={13} />
              </button>
            </div>
            <button
              id="btn-text-bold"
              className={`tool-btn ${curBold ? 'active' : ''}`}
              style={{ width: 32, height: 32 }}
              title="Bold (Ctrl+B)"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => onToggleTextStyle('bold')}
            >
              <Bold size={15} />
            </button>
            <button
              id="btn-text-underline"
              className={`tool-btn ${curUnderline ? 'active' : ''}`}
              style={{ width: 32, height: 32 }}
              title="Underline (Ctrl+U)"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => onToggleTextStyle('underline')}
            >
              <Underline size={15} />
            </button>
            <button
              id="btn-text-typewriter"
              className={`tool-btn ${curTypewriter ? 'active' : ''}`}
              style={{ width: 32, height: 32 }}
              title="Typewriter Style"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => onToggleTextStyle('typewriter')}
            >
              <TypewriterIcon size={16} />
            </button>
            <button
              className={`tool-btn ${curAlign === 'left' ? 'active' : ''}`}
              style={{ width: 32, height: 32 }}
              title="Align Left"
              onClick={() => onChangeTextAlign('left')}
            >
              <AlignLeft size={16} />
            </button>
            <button
              className={`tool-btn ${curAlign === 'center' ? 'active' : ''}`}
              style={{ width: 32, height: 32 }}
              title="Align Center"
              onClick={() => onChangeTextAlign('center')}
            >
              <AlignCenter size={16} />
            </button>
            <button
              className={`tool-btn ${curAlign === 'right' ? 'active' : ''}`}
              style={{ width: 32, height: 32 }}
              title="Align Right"
              onClick={() => onChangeTextAlign('right')}
            >
              <AlignRight size={16} />
            </button>
            {canFitToText && (
              <button
                className="tool-btn"
                style={{ width: 32, height: 32 }}
                title="Fit Frame to Text (hold Shift while scaling for custom frame)"
                onClick={onFitFrameToText}
              >
                <Shrink size={16} />
              </button>
            )}
            {firstUrls.length > 0 && (
              <button
                className="color-pill-btn"
                title={`Open ${firstUrls[0]}`}
                onClick={() => window.open(normalizeUrl(firstUrls[0]), '_blank', 'noopener,noreferrer')}
              >
                <ExternalLink size={14} />
                <span>Open Link</span>
              </button>
            )}
          </>
        )}

        {selectedItems.length >= 2 && (
          <div className="dropdown-anchor">
            <button
              className="color-pill-btn"
              onClick={() => setOpenMenu(openMenu === 'align' ? null : 'align')}
              title="Quick Align & Match Width"
            >
              <AlignHorizontalJustifyCenter size={15} />
              <span>Align</span>
            </button>
            {openMenu === 'align' && (
              <div className="popover-menu">
                <button className="popover-item" onClick={() => { onQuickAlign('left'); setOpenMenu(null); }}>Align Left + Stack</button>
                <button className="popover-item" onClick={() => { onQuickAlign('center_x'); setOpenMenu(null); }}>Align Center X</button>
                <button className="popover-item" onClick={() => { onQuickAlign('right'); setOpenMenu(null); }}>Align Right</button>
                <button className="popover-item" onClick={() => { onQuickAlign('top'); setOpenMenu(null); }}>Align Top + Row</button>
                <button className="popover-item" onClick={() => { onQuickAlign('center_y'); setOpenMenu(null); }}>Align Center Y</button>
                <button className="popover-item" onClick={() => { onQuickAlign('bottom'); setOpenMenu(null); }}>Align Bottom</button>
                <div style={{ height: 1, background: 'var(--border-subtle)', margin: '4px 0' }} />
                <button className="popover-item" onClick={() => { onQuickAlign('match_width'); setOpenMenu(null); }}>Match Width</button>
              </div>
            )}
          </div>
        )}

        {hasMindmapConnections && (
          <div className="dropdown-anchor">
            <button
              id="btn-arrange-mindmap"
              className="color-pill-btn"
              onClick={() => setOpenMenu(openMenu === 'mindmap' ? null : 'mindmap')}
              title="Quick Arrange Mindmap Hierarchy"
            >
              <GitBranch size={15} />
              <span>Arrange Mindmap</span>
              <ChevronDown size={13} />
            </button>
            {openMenu === 'mindmap' && (
              <div className="popover-menu" style={{ minWidth: 210 }}>
                <button
                  className="popover-item"
                  onClick={() => {
                    onArrangeMindmap('lr');
                    setOpenMenu(null);
                  }}
                >
                  Horizontal (Left → Right)
                </button>
                <button
                  className="popover-item"
                  onClick={() => {
                    onArrangeMindmap('tb');
                    setOpenMenu(null);
                  }}
                >
                  Vertical (Top → Bottom)
                </button>
              </div>
            )}
          </div>
        )}

        <div className="pill-divider" />
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--text-secondary)', padding: '0 4px' }}>
          <span>Opacity</span>
          <input
            type="range"
            min={10}
            max={100}
            value={Math.round((first.opacity ?? 1) * 100)}
            onChange={(e) => onChangeOpacity(Number(e.target.value) / 100)}
            style={{ width: 68, accentColor: 'var(--accent)' }}
          />
        </label>

        <div className="pill-divider" />
        <button className="tool-btn" style={{ width: 32, height: 32 }} title={allLocked ? 'Unlock' : 'Lock'} onClick={onToggleLock}>
          {allLocked ? <Lock size={15} /> : <Unlock size={15} />}
        </button>
        <button className="tool-btn" style={{ width: 32, height: 32 }} title="Duplicate (Ctrl+D)" onClick={onDuplicate}>
          <Copy size={15} />
        </button>
        <button className="tool-btn" style={{ width: 32, height: 32 }} title="Bring to Front" onClick={onBringToFront}>
          <ArrowUpToLine size={15} />
        </button>
        <button className="tool-btn" style={{ width: 32, height: 32 }} title="Send to Back" onClick={onSendToBack}>
          <ArrowDownToLine size={15} />
        </button>
        <button className="tool-btn danger" style={{ width: 32, height: 32 }} title="Delete (Del)" onClick={onDelete}>
          <Trash2 size={15} />
        </button>
      </div>
    </div>
  );
};

// ------------------------------------------------------------------
// Floating Ctrl+F Find Bar
// ------------------------------------------------------------------

interface FindBarProps {
  visible: boolean;
  query: string;
  onQueryChange: (q: string) => void;
  total: number;
  activeIdx: number;
  onNext: () => void;
  onPrev: () => void;
  onClose: () => void;
}

export const FindBar: React.FC<FindBarProps> = ({
  visible,
  query,
  onQueryChange,
  total,
  activeIdx,
  onNext,
  onPrev,
  onClose,
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  useEffect(() => {
    if (visible) {
      setTimeout(() => {
        inputRef.current?.focus();
        inputRef.current?.select();
      }, 10);
    }
  }, [visible]);

  if (!visible) return null;

  return (
    <div className="find-bar-wrap">
      <div className="floating-pill find-bar">
        <Search size={15} style={{ color: 'var(--text-secondary)' }} />
        <input
          ref={inputRef}
          type="text"
          placeholder="Find text in board..."
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              if (e.shiftKey) onPrev();
              else onNext();
            } else if (e.key === 'Escape') {
              onClose();
            }
          }}
        />
        <span className="find-count">{total > 0 ? `${activeIdx + 1} / ${total}` : query ? '0 / 0' : ''}</span>
        <button className="tool-btn" style={{ width: 28, height: 28 }} title="Previous (Shift+Enter)" onClick={onPrev}>
          <ChevronUp size={15} />
        </button>
        <button className="tool-btn" style={{ width: 28, height: 28 }} title="Next (Enter)" onClick={onNext}>
          <ChevronDown size={15} />
        </button>
        <button className="tool-btn" style={{ width: 28, height: 28 }} title="Close (Esc)" onClick={onClose}>
          <X size={15} />
        </button>
      </div>
    </div>
  );
};

// ------------------------------------------------------------------
// Top-Left Floating Material 3 Action Pill (matches Desktop board_tab.py)
// Undo / Redo | Save / Upload to Drive / Export | Canvas Background Dropdown
// ------------------------------------------------------------------

interface BoardTopLeftPillProps {
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onSaveNow: () => void;
  showUploadToDrive: boolean;
  onUploadToDrive: () => void;
  onExportPng: () => void;
  background: string;
  onChangeBackground: (bgKey: string) => void;
}

const BG_ORDER = ['plain', 'dot_grid', 'square_grid', 'warm_paper', 'dark_blueprint'] as const;

export const BoardTopLeftPill: React.FC<BoardTopLeftPillProps> = ({
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  onSaveNow,
  showUploadToDrive,
  onUploadToDrive,
  onExportPng,
  background,
  onChangeBackground,
}) => {
  const [bgMenuOpen, setBgMenuOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!bgMenuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setBgMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [bgMenuOpen]);

  const activePreset = CANVAS_BACKGROUNDS[background] ?? CANVAS_BACKGROUNDS.dot_grid;

  return (
    <div className="top-left-pill-wrap">
      <div className="floating-pill top-action-pill">
        <button
          className="tool-btn top-pill-icon-btn"
          style={{ opacity: canUndo ? 1 : 0.36 }}
          title="Undo (Ctrl+Z)"
          disabled={!canUndo}
          onClick={onUndo}
        >
          <Undo2 size={18} />
        </button>
        <button
          className="tool-btn top-pill-icon-btn"
          style={{ opacity: canRedo ? 1 : 0.36 }}
          title="Redo (Ctrl+Y)"
          disabled={!canRedo}
          onClick={onRedo}
        >
          <Redo2 size={18} />
        </button>

        <div className="pill-divider" />

        <button
          id="btn-save-board"
          className="tool-btn top-pill-icon-btn"
          title="Save & Sync Now"
          onClick={onSaveNow}
        >
          <Save size={18} />
        </button>

        {showUploadToDrive && (
          <button
            className="tool-btn top-pill-icon-btn"
            title="Save Board to Google Drive"
            onClick={onUploadToDrive}
          >
            <CloudUpload size={18} />
          </button>
        )}

        <button
          id="btn-export-png"
          className="tonal-action-pill"
          title="Export High-Res PNG"
          onClick={onExportPng}
        >
          <Download size={16} />
          <span>Export</span>
        </button>

        <div className="pill-divider" />

        <div className="dropdown-anchor" ref={dropdownRef}>
          <button
            id="btn-canvas-bg"
            className={`bg-dropdown-pill ${bgMenuOpen ? 'open' : ''}`}
            title="Canvas Background"
            onClick={() => setBgMenuOpen((o) => !o)}
          >
            <span
              className="bg-swatch-sq"
              style={{ backgroundColor: activePreset.bgHex }}
            />
            <span className="bg-dropdown-label">{activePreset.label}</span>
            <ChevronDown size={15} className="bg-dropdown-chevron" />
          </button>

          {bgMenuOpen && (
            <div className="popover-menu bg-dropdown-menu">
              {BG_ORDER.map((key) => {
                const preset = CANVAS_BACKGROUNDS[key];
                if (!preset) return null;
                const isActive = preset.key === activePreset.key;
                return (
                  <button
                    key={preset.key}
                    className={`popover-item bg-menu-item ${isActive ? 'active' : ''}`}
                    onClick={() => {
                      onChangeBackground(preset.key);
                      setBgMenuOpen(false);
                    }}
                  >
                    <span className="bg-swatch-sq" style={{ backgroundColor: preset.bgHex }} />
                    <span style={{ flex: 1 }}>{preset.label}</span>
                    {isActive && <Check size={14} style={{ color: 'var(--accent)' }} />}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

// ------------------------------------------------------------------
// Top-Right Floating Material 3 Status & Zoom Pill (matches Desktop board_tab.py)
// Sync Status | - 100% + Fit | Find (Ctrl+F)
// ------------------------------------------------------------------

interface BoardTopRightPillProps {
  source: 'local' | 'drive';
  syncStatus: SyncStatus;
  onSyncNow: () => void;
  zoom: number;
  onZoomOut: () => void;
  onResetZoom: () => void;
  onZoomIn: () => void;
  onFitToContent: () => void;
  onOpenFind: () => void;
}

export const BoardTopRightPill: React.FC<BoardTopRightPillProps> = ({
  source,
  syncStatus,
  onSyncNow,
  zoom,
  onZoomOut,
  onResetZoom,
  onZoomIn,
  onFitToContent,
  onOpenFind,
}) => (
  <div className="top-right-pill-wrap">
    <div className="floating-pill top-action-pill">
      {source === 'drive' ? (
        <button
          id="btn-sync-now"
          className={`sync-status-pill ${syncStatus}`}
          onClick={onSyncNow}
          title="Click to pull & sync with Google Drive now"
        >
          {syncStatus === 'syncing' ? (
            <RefreshCw size={14} className="spin" />
          ) : (
            <Cloud size={14} />
          )}
          <span className="hide-sm">
            {syncStatus === 'syncing'
              ? 'Syncing...'
              : syncStatus === 'synced'
                ? 'Synced'
                : syncStatus === 'dirty'
                  ? 'Save Changes'
                  : syncStatus === 'error'
                    ? 'Retry Sync'
                    : 'Drive Sync'}
          </span>
        </button>
      ) : (
        <span className="sync-status-pill local" title="Saved locally in browser">
          <HardDrive size={14} />
          <span className="hide-sm">Local</span>
        </span>
      )}

      <div className="pill-divider" />

      <button className="tool-btn top-pill-sm-btn" title="Zoom Out" onClick={onZoomOut}>
        <Minus size={16} />
      </button>
      <button className="zoom-label" title="Reset Zoom to 100%" onClick={onResetZoom}>
        {Math.round(zoom * 100)}%
      </button>
      <button className="tool-btn top-pill-sm-btn" title="Zoom In" onClick={onZoomIn}>
        <Plus size={16} />
      </button>

      <button
        id="btn-fit-canvas"
        className="tonal-action-pill fit-pill-btn"
        title="Fit to Content"
        onClick={onFitToContent}
      >
        <span>Fit</span>
      </button>

      <div className="pill-divider" />

      <button
        id="btn-open-find"
        className="tool-btn top-pill-icon-btn"
        title="Find Text (Ctrl+F)"
        onClick={onOpenFind}
      >
        <Search size={17} />
      </button>
    </div>
  </div>
);
