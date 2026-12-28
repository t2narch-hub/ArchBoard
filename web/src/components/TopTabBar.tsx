import React, { useState } from 'react';
import {
  Cloud,
  CloudOff,
  HardDrive,
  Home,
  Moon,
  Plus,
  Settings,
  Sun,
  X,
} from 'lucide-react';
import { GoogleUserInfo, StoredBoardRecord } from '../types/board';

interface TopTabBarProps {
  openTabs: StoredBoardRecord[];
  activeTabId: string; // 'home' or record.id
  onSelectTab: (id: string) => void;
  onCloseTab: (id: string) => void;
  onNewBoard: () => void;
  onRenameBoard: (id: string, newName: string) => void;
  darkMode: boolean;
  onToggleTheme: () => void;
  onOpenSettings: () => void;
  driveUser: GoogleUserInfo | null;
  onConnectDrive: () => void;
}

export const TopTabBar: React.FC<TopTabBarProps> = ({
  openTabs,
  activeTabId,
  onSelectTab,
  onCloseTab,
  onNewBoard,
  onRenameBoard,
  darkMode,
  onToggleTheme,
  onOpenSettings,
  driveUser,
  onConnectDrive,
}) => {
  const [editingTabId, setEditingTabId] = useState<string | null>(null);
  const [draftName, setDraftName] = useState('');

  const commitRename = (id: string) => {
    const trimmed = draftName.trim();
    setEditingTabId(null);
    if (trimmed) onRenameBoard(id, trimmed);
  };

  return (
    <header className="tab-strip">
      <div className="tab-strip-left">
        <button
          id="tab-home"
          className={`tab-item home-tab ${activeTabId === 'home' ? 'active' : ''}`}
          onClick={() => onSelectTab('home')}
          title="Home Dashboard"
        >
          <Home size={16} />
          <span>Home</span>
        </button>

        {openTabs.map((tab) => {
          const isActive = tab.id === activeTabId;
          const isEditing = editingTabId === tab.id;
          return (
            <div
              key={tab.id}
              className={`tab-item ${isActive ? 'active' : ''}`}
              onClick={() => onSelectTab(tab.id)}
              onDoubleClick={() => {
                setEditingTabId(tab.id);
                setDraftName(tab.doc.name);
              }}
              title="Double-click to rename board"
            >
              {tab.source === 'drive' ? <Cloud size={15} /> : <HardDrive size={15} />}
              {isEditing ? (
                <input
                  className="tab-rename-input"
                  value={draftName}
                  autoFocus
                  onClick={(e) => e.stopPropagation()}
                  onChange={(e) => setDraftName(e.target.value)}
                  onBlur={() => commitRename(tab.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') commitRename(tab.id);
                    else if (e.key === 'Escape') setEditingTabId(null);
                  }}
                />
              ) : (
                <span className="tab-title">
                  {tab.doc.name}
                  {tab.dirty ? ' •' : ''}
                </span>
              )}
              <button
                className="tab-close-btn"
                title="Close tab"
                onClick={(e) => {
                  e.stopPropagation();
                  onCloseTab(tab.id);
                }}
              >
                <X size={13} />
              </button>
            </div>
          );
        })}

        <button id="btn-new-tab" className="tab-add-btn" title="New Board (Ctrl+N)" onClick={onNewBoard}>
          <Plus size={18} />
        </button>
      </div>

      <div className="tab-strip-right">
        {driveUser ? (
          <button className="pill-btn" onClick={onOpenSettings} title={`Connected: ${driveUser.email}`}>
            <Cloud size={14} style={{ color: 'var(--accent)' }} />
            <span className="hide-sm">{driveUser.displayName || driveUser.email}</span>
          </button>
        ) : (
          <button id="btn-connect-drive-top" className="pill-btn" onClick={onConnectDrive} title="Connect Google Drive">
            <CloudOff size={14} />
            <span className="hide-sm">Connect Drive</span>
          </button>
        )}

        <button
          id="btn-toggle-theme"
          className="icon-circle-btn"
          title={darkMode ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
          onClick={onToggleTheme}
        >
          {darkMode ? <Sun size={16} /> : <Moon size={16} />}
        </button>

        <button id="btn-open-settings" className="icon-circle-btn" title="Settings & Export" onClick={onOpenSettings}>
          <Settings size={16} />
        </button>
      </div>
    </header>
  );
};
