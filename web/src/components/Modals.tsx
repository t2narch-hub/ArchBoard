import React, { useRef, useState } from 'react';
import { Check, Cloud, Copy, Download, HardDrive, LogOut, Upload, X } from 'lucide-react';
import { CANVAS_BACKGROUNDS, GoogleUserInfo } from '../types/board';

// ------------------------------------------------------------------
// New Board Modal (Local Browser or Google Drive)
// ------------------------------------------------------------------

interface NewBoardModalProps {
  visible: boolean;
  driveConnected: boolean;
  defaultBackground: string;
  onClose: () => void;
  onCreate: (name: string, target: 'local' | 'drive', background: string) => void;
}

export const NewBoardModal: React.FC<NewBoardModalProps> = ({
  visible,
  driveConnected,
  defaultBackground,
  onClose,
  onCreate,
}) => {
  const [name, setName] = useState('Untitled Board');
  const [target, setTarget] = useState<'local' | 'drive'>(driveConnected ? 'drive' : 'local');
  const [bg, setBg] = useState(defaultBackground || 'dot_grid');

  if (!visible) return null;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    onCreate(name.trim() || 'Untitled Board', target, bg);
    setName('Untitled Board');
    onClose();
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <div className="modal-head">
          <h2>Create New Board</h2>
          <button type="button" className="icon-circle-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <div className="form-group">
          <label className="form-label">Board Name</label>
          <input
            className="form-input"
            value={name}
            autoFocus
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Concept Sketch, Sprint Notes..."
          />
        </div>

        <div className="form-group">
          <label className="form-label">Storage Location</label>
          <div className="choice-row">
            <button
              type="button"
              className={`choice-card ${target === 'local' ? 'active' : ''}`}
              onClick={() => setTarget('local')}
            >
              <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <HardDrive size={15} /> Local Browser
              </strong>
              <span>Instant offline storage in IndexedDB</span>
            </button>
            <button
              type="button"
              className={`choice-card ${target === 'drive' ? 'active' : ''}`}
              onClick={() => setTarget('drive')}
            >
              <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <Cloud size={15} /> Google Drive
              </strong>
              <span>{driveConnected ? 'Syncs with ArchBoard Desktop' : 'Connect Google Drive first'}</span>
            </button>
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">Canvas Background</label>
          <select className="form-input" value={bg} onChange={(e) => setBg(e.target.value)}>
            {Object.values(CANVAS_BACKGROUNDS).map((p) => (
              <option key={p.key} value={p.key}>
                {p.label}
              </option>
            ))}
          </select>
        </div>

        <div className="modal-footer">
          <button type="button" className="pill-btn" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="pill-btn primary">
            Create Board
          </button>
        </div>
      </form>
    </div>
  );
};

// ------------------------------------------------------------------
// Settings & Google Drive Web OAuth Setup Modal
// ------------------------------------------------------------------

interface SettingsModalProps {
  visible: boolean;
  darkMode: boolean;
  onToggleTheme: () => void;
  activeBackground: string | null;
  onChangeBackground: (bg: string) => void;
  clientId: string;
  onSaveClientId: (cid: string) => void;
  driveUser: GoogleUserInfo | null;
  savedDriveEmail: string | null;
  tokenExpiresAt: number | null;
  onConnectDrive: () => void;
  onSwitchDriveAccount: () => void;
  onDisconnectDrive: () => void;
  hasActiveBoard: boolean;
  onExportPng: () => void;
  onExportJson: () => void;
  onImportJson: (file: File) => void;
  onClose: () => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  visible,
  darkMode,
  onToggleTheme,
  activeBackground,
  onChangeBackground,
  clientId,
  onSaveClientId,
  driveUser,
  savedDriveEmail,
  tokenExpiresAt,
  onConnectDrive,
  onSwitchDriveAccount,
  onDisconnectDrive,
  hasActiveBoard,
  onExportPng,
  onExportJson,
  onImportJson,
  onClose,
}) => {
  const [draftCid, setDraftCid] = useState(clientId);
  const [copiedOrigin, setCopiedOrigin] = useState(false);
  const jsonInputRef = useRef<HTMLInputElement | null>(null);

  if (!visible) return null;

  const currentOrigin = typeof window !== 'undefined' ? window.location.origin : 'https://t2narch-hub.github.io';

  const copyOrigin = () => {
    void navigator.clipboard?.writeText(currentOrigin);
    setCopiedOrigin(true);
    setTimeout(() => setCopiedOrigin(false), 1800);
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>Settings &amp; Google Drive Sync</h2>
          <button type="button" className="icon-circle-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        {/* Appearance */}
        <div className="form-group">
          <label className="form-label">Appearance</label>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <button type="button" className="pill-btn" onClick={onToggleTheme}>
              {darkMode ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            </button>
            {activeBackground && (
              <select
                className="form-input"
                style={{ width: 'auto', flex: 1, minWidth: 160 }}
                value={activeBackground}
                onChange={(e) => onChangeBackground(e.target.value)}
              >
                {Object.values(CANVAS_BACKGROUNDS).map((p) => (
                  <option key={p.key} value={p.key}>
                    Canvas: {p.label}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        {/* Google Drive Sync */}
        <div className="form-group">
          <label className="form-label">Google Drive Sync (My Drive / ArchBoard)</label>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            {driveUser ? (
              <>
                <span style={{ fontSize: 13, color: 'var(--success)', fontWeight: 600 }}>
                  Connected as {driveUser.email}
                </span>
                <button type="button" className="pill-btn" onClick={onSwitchDriveAccount}>
                  Switch Account
                </button>
                <button type="button" className="pill-btn" onClick={onDisconnectDrive}>
                  <LogOut size={14} /> Sign Out
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className="pill-btn primary"
                  onClick={() => {
                    if (draftCid.trim() !== clientId.trim()) onSaveClientId(draftCid);
                    onConnectDrive();
                  }}
                >
                  <Cloud size={14} /> {savedDriveEmail ? `Reconnect (${savedDriveEmail})` : 'Connect Google Drive'}
                </button>
                {savedDriveEmail && (
                  <button
                    type="button"
                    className="pill-btn"
                    onClick={() => {
                      if (draftCid.trim() !== clientId.trim()) onSaveClientId(draftCid);
                      onSwitchDriveAccount();
                    }}
                  >
                    Switch Account
                  </button>
                )}
              </>
            )}
          </div>
          {driveUser && (
            <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 6 }}>
              Session persists across browser tabs &amp; auto-renews while open
              {tokenExpiresAt ? ` (next renewal in ~${Math.max(1, Math.round((tokenExpiresAt - Date.now()) / 60_000))}m)` : ''}.
            </div>
          )}

          <details className="guide-box" style={{ marginTop: 12 }}>
            <summary style={{ cursor: 'pointer', fontWeight: 600, color: 'var(--text-primary)' }}>
              Advanced: Custom Web OAuth Client ID
            </summary>
            <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
              <input
                className="form-input"
                value={draftCid}
                onChange={(e) => setDraftCid(e.target.value)}
                placeholder="1234567890-xxxx.apps.googleusercontent.com"
              />
              <button type="button" className="pill-btn primary" onClick={() => onSaveClientId(draftCid)}>
                Save
              </button>
            </div>
            <p style={{ marginTop: 8 }}>
              Authorized JavaScript origin:{' '}
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'nowrap' }}>
                <code>{currentOrigin}</code>
                <button
                  type="button"
                  onClick={copyOrigin}
                  style={{
                    border: 'none',
                    background: 'transparent',
                    color: 'var(--accent)',
                    cursor: 'pointer',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 3,
                    fontWeight: 600,
                  }}
                >
                  {copiedOrigin ? <Check size={12} /> : <Copy size={12} />}
                  {copiedOrigin ? 'Copied' : 'Copy'}
                </button>
              </span>
            </p>
          </details>
        </div>

        {/* Export / Import */}
        <div className="form-group">
          <label className="form-label">Export &amp; Interoperability</label>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {hasActiveBoard && (
              <>
                <button type="button" className="pill-btn" onClick={onExportPng}>
                  <Download size={14} /> Export PNG
                </button>
                <button type="button" className="pill-btn" onClick={onExportJson}>
                  <Download size={14} /> Download board.json
                </button>
              </>
            )}
            <button type="button" className="pill-btn" onClick={() => jsonInputRef.current?.click()}>
              <Upload size={14} /> Import board.json
            </button>
            <input
              ref={jsonInputRef}
              type="file"
              accept=".json,application/json"
              style={{ display: 'none' }}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) onImportJson(f);
                e.target.value = '';
              }}
            />
          </div>
        </div>

        <div className="modal-footer">
          <button type="button" className="pill-btn primary" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
