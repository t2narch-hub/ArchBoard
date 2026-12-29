import React, { useMemo, useState } from 'react';
import {
  Cloud,
  CloudUpload,
  HardDrive,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import { DriveEntry, GoogleUserInfo, StoredBoardRecord } from '../types/board';

interface HomeViewProps {
  localBoards: StoredBoardRecord[];
  driveBoards: DriveEntry[];
  driveUser: GoogleUserInfo | null;
  savedDriveEmail?: string | null;
  driveLoading: boolean;
  onCreateBoard: () => void;
  onOpenLocalBoard: (record: StoredBoardRecord) => void;
  onDeleteLocalBoard: (record: StoredBoardRecord) => void;
  onUploadLocalToDrive: (record: StoredBoardRecord) => void;
  onOpenDriveBoard: (entry: DriveEntry) => void;
  onDeleteDriveBoard: (entry: DriveEntry) => void;
  onRefreshDrive: () => void;
  onConnectDrive: () => void;
}

function formatDateShort(iso?: string): string {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

export const HomeView: React.FC<HomeViewProps> = ({
  localBoards,
  driveBoards,
  driveUser,
  savedDriveEmail,
  driveLoading,
  onCreateBoard,
  onOpenLocalBoard,
  onDeleteLocalBoard,
  onUploadLocalToDrive,
  onOpenDriveBoard,
  onDeleteDriveBoard,
  onRefreshDrive,
  onConnectDrive,
}) => {
  const [query, setQuery] = useState('');
  const q = query.trim().toLowerCase();

  const filteredDrive = useMemo(
    () => driveBoards.filter((b) => b.isBoard && (!q || b.displayName.toLowerCase().includes(q))),
    [driveBoards, q],
  );

  const filteredLocal = useMemo(
    () => localBoards.filter((b) => b.source === 'local' && (!q || b.doc.name.toLowerCase().includes(q))),
    [localBoards, q],
  );

  return (
    <main className="home-scroll">
      <div className="home-inner">
        <div className="home-header">
          <div className="home-brand">
            <img src={`${import.meta.env.BASE_URL}app_icon.png`} alt="ArchBoard Web" />
            <div>
              <h1>ArchBoard Web</h1>
              <p>Infinite Whiteboard for Screenshots, Images, Mindmaps &amp; Desktop Google Drive Sync</p>
            </div>
          </div>

          <div className="home-actions">
            <div className="search-box">
              <Search size={15} style={{ color: 'var(--text-muted)' }} />
              <input
                type="text"
                placeholder="Filter boards..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <button id="btn-home-new-board" className="pill-btn primary" onClick={onCreateBoard}>
              <Plus size={16} />
              <span>New Board</span>
            </button>
          </div>
        </div>

        {/* Google Drive Synced Boards Section */}
        <section className="home-section">
          <div className="section-bar">
            <div className="section-title">
              <Cloud size={17} style={{ color: 'var(--accent)' }} />
              <span>Google Drive · My Drive / ArchBoard</span>
              {driveUser && <span className="section-badge">{filteredDrive.length}</span>}
            </div>
            {driveUser && (
              <button className="pill-btn" onClick={onRefreshDrive} disabled={driveLoading}>
                <RefreshCw size={14} className={driveLoading ? 'spin' : ''} />
                <span>{driveLoading ? 'Loading...' : 'Refresh'}</span>
              </button>
            )}
          </div>

          {!driveUser ? (
            <div className="drive-connect-banner">
              <div>
                <h3>Sync Two-Way with ArchBoard Desktop via Google Drive</h3>
                <p>
                  Sign in with Google using the minimal <code>drive.file</code> scope (same Google Cloud Project as
                  ArchBoard Desktop) to open, edit, and 3-way merge your <code>.archboard</code> boards across PC,
                  Mac, and iPad.
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  id="btn-home-connect-drive"
                  className="pill-btn primary"
                  onClick={onConnectDrive}
                  title={savedDriveEmail ? `Quick 1-click reconnect (${savedDriveEmail})` : 'Connect Google Drive'}
                >
                  <Cloud size={15} />
                  <span>{savedDriveEmail ? 'Reconnect Google Drive' : 'Connect Google Drive'}</span>
                </button>
              </div>
            </div>
          ) : filteredDrive.length === 0 ? (
            <div className="empty-state">
              {driveLoading
                ? 'Loading boards from My Drive / ArchBoard...'
                : 'No Google Drive boards found in My Drive / ArchBoard yet. Click "New Board" and choose Google Drive!'}
            </div>
          ) : (
            <div className="board-grid">
              {filteredDrive.map((entry) => (
                <div key={entry.fileId} className="board-card" onClick={() => onOpenDriveBoard(entry)}>
                  <div className="board-thumb">
                    {entry.thumbnailDataUrl ? (
                      <img src={entry.thumbnailDataUrl} alt={entry.displayName} />
                    ) : (
                      <Cloud size={28} />
                    )}
                    <span className="board-source-chip">Google Drive</span>
                  </div>
                  <div className="board-card-body">
                    <div className="board-card-meta">
                      <div className="board-card-name" title={entry.displayName}>
                        {entry.displayName}
                      </div>
                      <div className="board-card-sub">{formatDateShort(entry.modifiedTime)}</div>
                    </div>
                    <div className="board-card-actions">
                      <button
                        className="icon-circle-btn"
                        title="Move board to Google Drive Trash"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteDriveBoard(entry);
                        }}
                      >
                        <Trash2 size={15} style={{ color: 'var(--danger)' }} />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Local Browser Boards Section */}
        <section className="home-section">
          <div className="section-bar">
            <div className="section-title">
              <HardDrive size={17} />
              <span>Local Browser Boards</span>
              <span className="section-badge">{filteredLocal.length}</span>
            </div>
          </div>

          {filteredLocal.length === 0 ? (
            <div className="empty-state">
              No local boards yet. Click <strong>New Board</strong> to start sketching, pasting screenshots (
              <code>Ctrl+V</code>), or building Mindmaps right in your browser!
            </div>
          ) : (
            <div className="board-grid">
              {filteredLocal.map((rec) => {
                const count = rec.doc.items.filter((i) => !i.deleted).length;
                return (
                  <div key={rec.id} className="board-card" onClick={() => onOpenLocalBoard(rec)}>
                    <div className="board-thumb">
                      {rec.thumbnailDataUrl ? (
                        <img src={rec.thumbnailDataUrl} alt={rec.doc.name} />
                      ) : (
                        <HardDrive size={26} />
                      )}
                      <span className="board-source-chip">Local</span>
                    </div>
                    <div className="board-card-body">
                      <div className="board-card-meta">
                        <div className="board-card-name" title={rec.doc.name}>
                          {rec.doc.name}
                        </div>
                        <div className="board-card-sub">
                          {count} {count === 1 ? 'item' : 'items'} · {formatDateShort(rec.doc.updated_at)}
                        </div>
                      </div>
                      <div className="board-card-actions">
                        {driveUser && (
                          <button
                            className="icon-circle-btn"
                            title="Upload & link this board to Google Drive"
                            onClick={(e) => {
                              e.stopPropagation();
                              onUploadLocalToDrive(rec);
                            }}
                          >
                            <CloudUpload size={15} style={{ color: 'var(--accent)' }} />
                          </button>
                        )}
                        <button
                          className="icon-circle-btn"
                          title="Delete local board"
                          onClick={(e) => {
                            e.stopPropagation();
                            onDeleteLocalBoard(rec);
                          }}
                        >
                          <Trash2 size={15} style={{ color: 'var(--danger)' }} />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </main>
  );
};
