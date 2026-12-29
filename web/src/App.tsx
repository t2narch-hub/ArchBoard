import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BoardDocument,
  BoardItem,
  DriveEntry,
  GoogleUserInfo,
  StoredBoardRecord,
  SyncStatus,
  TextAlignMode,
  ToolId,
  cloneDocument,
  cloneItem,
  createEmptyDocument,
  minZIndex,
  newId,
  nextZIndex,
  normalizeDocument,
  utcNowIso,
} from './types/board';
import {
  arrangeMindmapLayout,
  computeShapeAutofitSize,
  computeShapeFitToTextAtWidth,
  computeStickyAutofitHeight,
  computeTextboxAutofitSize,
  computeTextboxWrappedSize,
  connectorZIndex,
  findMatchesInDocument,
  itemBoundingRect,
  resolveShapeFontSize,
  selectionHasMindmapConnections,
  stripRunAttribute,
} from './core/geometry';
import {
  deleteStoredBoard,
  listStoredBoards,
  saveStoredBoard,
} from './core/storage';
import {
  LS_TOKEN_KEY,
  TOKEN_PROACTIVE_REFRESH_LEAD_MS,
  clearCachedAccessToken,
  clearSavedDriveEmail,
  getCachedAccessToken,
  getCachedAccessTokenInfo,
  getSavedClientId,
  getSavedDriveEmail,
  requestDriveAccessToken,
  revokeDriveAccessToken,
  saveClientId,
  saveDriveEmail,
  trySilentDriveRefresh,
} from './sync/googleAuth';
import { DriveAuthExpiredError, WebDriveClient } from './sync/driveClient';
import { InfiniteCanvas, InfiniteCanvasHandle } from './canvas/InfiniteCanvas';
import { updateAttachedConnectors } from './canvas/renderer';
import { TopTabBar } from './components/TopTabBar';
import { HomeView } from './components/HomeView';
import {
  BoardTopLeftPill,
  BoardTopRightPill,
  BottomToolbar,
  ContextBar,
  FindBar,
} from './components/BoardOverlays';
import { NewBoardModal, SettingsModal } from './components/Modals';

interface UndoHistory {
  past: BoardDocument[];
  future: BoardDocument[];
}

function createStarterBoard(): StoredBoardRecord {
  const doc = createEmptyDocument('Welcome Board', 'dot_grid');
  const now = utcNowIso();
  const rootId = newId();
  const n1Id = newId();
  const n2Id = newId();
  doc.items = [
    {
      id: rootId,
      kind: 'shape',
      x: -110,
      y: -36,
      width: 220,
      height: 72,
      rotation: 0,
      z_index: 2,
      opacity: 1,
      locked: false,
      data: {
        shape_type: 'rect',
        stroke_color: '#1A73E8',
        fill_color: '#FFFFFF',
        stroke_width: 2.4,
        text: 'ArchBoard Web',
        font_size: 16,
        text_align: 'center',
      },
      created_at: now,
      updated_at: now,
      deleted: false,
    },
    {
      id: n1Id,
      kind: 'shape',
      x: 210,
      y: -110,
      width: 240,
      height: 68,
      rotation: 0,
      z_index: 3,
      opacity: 1,
      locked: false,
      data: {
        shape_type: 'rect',
        stroke_color: '#16A34A',
        fill_color: '#FFFFFF',
        stroke_width: 2.2,
        text: 'Paste Screenshot (Ctrl+V)',
        font_size: 14,
        text_align: 'center',
      },
      created_at: now,
      updated_at: now,
      deleted: false,
    },
    {
      id: n2Id,
      kind: 'shape',
      x: 210,
      y: 30,
      width: 240,
      height: 68,
      rotation: 0,
      z_index: 4,
      opacity: 1,
      locked: false,
      data: {
        shape_type: 'rect',
        stroke_color: '#EA580C',
        fill_color: '#FFFFFF',
        stroke_width: 2.2,
        text: 'Sync 2-Way with Desktop',
        font_size: 14,
        text_align: 'center',
      },
      created_at: now,
      updated_at: now,
      deleted: false,
    },
    {
      id: newId(),
      kind: 'connector',
      x: 110,
      y: 0,
      width: 10,
      height: 10,
      rotation: 0,
      z_index: 1,
      opacity: 1,
      locked: false,
      data: {
        start_item_id: rootId,
        start_port: 'right',
        end_item_id: n1Id,
        end_port: 'left',
        start_pt: [110, 0],
        end_pt: [210, -76],
        stroke_color: '#2563EB',
        stroke_width: 2.5,
        arrow_end: true,
        curved: true,
      },
      created_at: now,
      updated_at: now,
      deleted: false,
    },
    {
      id: newId(),
      kind: 'connector',
      x: 110,
      y: 0,
      width: 10,
      height: 10,
      rotation: 0,
      z_index: 1,
      opacity: 1,
      locked: false,
      data: {
        start_item_id: rootId,
        start_port: 'right',
        end_item_id: n2Id,
        end_port: 'left',
        start_pt: [110, 0],
        end_pt: [210, 64],
        stroke_color: '#2563EB',
        stroke_width: 2.5,
        arrow_end: true,
        curved: true,
      },
      created_at: now,
      updated_at: now,
      deleted: false,
    },
    {
      id: newId(),
      kind: 'sticky',
      x: -360,
      y: -90,
      width: 210,
      height: 180,
      rotation: 0,
      z_index: 5,
      opacity: 1,
      locked: false,
      data: {
        text: 'Quick Tips:\n• Ctrl+V to paste screenshots\n• Drag blue dots to branch Mindmaps\n• Double-click text to edit\n• Ctrl+F to find & auto-zoom',
        bg_color: '#FEF08A',
        border_color: '#CA8A04',
        text_color: '#1E293B',
        font_size: 13,
      },
      created_at: now,
      updated_at: now,
      deleted: false,
    },
  ];
  return {
    id: doc.board_id,
    source: 'local',
    doc,
  };
}

export function App() {
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    try {
      return localStorage.getItem('archboard_web_theme') === 'dark';
    } catch {
      return false;
    }
  });

  const [storedBoards, setStoredBoards] = useState<StoredBoardRecord[]>([]);
  const [openTabs, setOpenTabs] = useState<StoredBoardRecord[]>([]);
  const [activeTabId, setActiveTabId] = useState<string>('home');

  // Tool & Canvas State
  const [tool, setTool] = useState<ToolId>('select');
  const [strokeColor, setStrokeColor] = useState<string>('#1E293B');
  const [strokeWidth, setStrokeWidth] = useState<number>(3);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [zoom, setZoom] = useState<number>(1);
  const [histories, setHistories] = useState<Record<string, UndoHistory>>({});
  const [inlineStyleState, setInlineStyleState] = useState<{
    bold: boolean;
    underline: boolean;
    typewriter: boolean;
  } | null>(null);

  // Find Bar
  const [findOpen, setFindOpen] = useState(false);
  const [findQuery, setFindQuery] = useState('');
  const [activeFindIdx, setActiveFindIdx] = useState(0);

  // Modals & Toasts
  const [newBoardOpen, setNewBoardOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  // Google Drive Auth & Sync State
  const [clientId, setClientId] = useState<string>(() => getSavedClientId());
  const [driveClient, setDriveClient] = useState<WebDriveClient | null>(null);
  const [driveUser, setDriveUser] = useState<GoogleUserInfo | null>(null);
  const [savedDriveEmail, setSavedDriveEmail] = useState<string | null>(() => getSavedDriveEmail());
  const [tokenExpiresAt, setTokenExpiresAt] = useState<number | null>(null);
  const [driveRootId, setDriveRootId] = useState<string | null>(null);
  const [driveBoards, setDriveBoards] = useState<DriveEntry[]>([]);
  const [driveLoading, setDriveLoading] = useState(false);
  const [syncStatuses, setSyncStatuses] = useState<Record<string, SyncStatus>>({});

  const canvasRef = useRef<InfiniteCanvasHandle | null>(null);
  const openTabsRef = useRef(openTabs);
  openTabsRef.current = openTabs;
  const activeTabIdRef = useRef(activeTabId);
  activeTabIdRef.current = activeTabId;
  const syncTimerRef = useRef<number | null>(null);
  const syncingRef = useRef(false);
  const editVersionRef = useRef<Map<string, number>>(new Map());
  const isInlineEditingRef = useRef(false);
  const pendingResyncTabsRef = useRef<Set<string>>(new Set());

  const bumpEditVersion = useCallback((tid: string) => {
    const next = (editVersionRef.current.get(tid) ?? 0) + 1;
    editVersionRef.current.set(tid, next);
    return next;
  }, []);

  const showToast = useCallback((msg: string) => {
    setToastMsg(msg);
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToastMsg(null), 2600);
  }, []);

  // Apply Dark/Light theme to DOM
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', darkMode ? 'dark' : 'light');
    try {
      localStorage.setItem('archboard_web_theme', darkMode ? 'dark' : 'light');
    } catch {
      // ignore
    }
  }, [darkMode]);

  // Load local IndexedDB boards on startup
  useEffect(() => {
    void listStoredBoards().then(async (rows) => {
      if (rows.length === 0) {
        const starter = createStarterBoard();
        await saveStoredBoard(starter);
        setStoredBoards([starter]);
      } else {
        setStoredBoards(rows);
      }
    });
  }, []);

  // Refresh Google Drive board list
  const refreshDriveBoards = useCallback(
    async (clientOverride?: WebDriveClient, rootOverride?: string) => {
      const cli = clientOverride ?? driveClient;
      if (!cli) return;
      setDriveLoading(true);
      try {
        let rootId = rootOverride ?? driveRootId;
        if (!rootId) {
          const root = await cli.ensureDefaultRootFolder('ArchBoard');
          rootId = root.fileId;
          setDriveRootId(rootId);
        }
        const entries = await cli.listFolder(rootId);
        setDriveBoards(entries);
        // Load thumbnails lazily in background
        for (const entry of entries) {
          if (!entry.isBoard) continue;
          void cli.downloadThumbnailDataUrl(entry.fileId).then((thumb) => {
            if (!thumb) return;
            setDriveBoards((prev) =>
              prev.map((e) => (e.fileId === entry.fileId ? { ...e, thumbnailDataUrl: thumb } : e)),
            );
          });
        }
      } catch (err) {
        if (err instanceof DriveAuthExpiredError) {
          const cid = clientId.trim() || getSavedClientId();
          const renewed = await trySilentDriveRefresh(cid, driveUser?.email || getSavedDriveEmail());
          if (renewed) {
            const freshCli = new WebDriveClient(renewed.token);
            setDriveClient(freshCli);
            setTokenExpiresAt(renewed.expiresAt);
            try {
              const root = await freshCli.ensureDefaultRootFolder('ArchBoard');
              setDriveRootId(root.fileId);
              const entries = await freshCli.listFolder(root.fileId);
              setDriveBoards(entries);
              return;
            } catch {
              // Fall through to expired state below
            }
          }
          clearCachedAccessToken();
          setDriveClient(null);
          setDriveUser(null);
          setTokenExpiresAt(null);
          showToast('Google Drive session expired — click Connect Drive to reconnect.');
        } else {
          showToast(err instanceof Error ? err.message : 'Failed to list Google Drive boards');
        }
      } finally {
        setDriveLoading(false);
      }
    },
    [clientId, driveClient, driveRootId, driveUser, showToast],
  );

  const renewDriveClientSilently = useCallback(async (): Promise<WebDriveClient | null> => {
    const cid = clientId.trim() || getSavedClientId();
    const hint = driveUser?.email || getSavedDriveEmail();
    if (!cid || !hint) return null;
    const renewed = await trySilentDriveRefresh(cid, hint);
    if (!renewed) return null;
    const freshCli = new WebDriveClient(renewed.token);
    setDriveClient(freshCli);
    setTokenExpiresAt(renewed.expiresAt);
    if (!driveUser) {
      try {
        const user = await freshCli.getUserInfo();
        setDriveUser(user);
        saveDriveEmail(user.email);
        setSavedDriveEmail(user.email);
        void refreshDriveBoards(freshCli);
      } catch {
        // Keep fresh client; user info will resolve on next call
      }
    }
    return freshCli;
  }, [clientId, driveUser, refreshDriveBoards]);

  // Auto-restore cached localStorage token (persists across closed/new tabs for ~1h)
  // or attempt a 1-time silent refresh if a previous Google account email is remembered
  useEffect(() => {
    let cancelled = false;
    const restoreSession = async () => {
      const info = getCachedAccessTokenInfo();
      if (info) {
        const cli = new WebDriveClient(info.token);
        try {
          const user = await cli.getUserInfo();
          if (cancelled) return;
          setDriveClient(cli);
          setDriveUser(user);
          setTokenExpiresAt(info.expiresAt);
          saveDriveEmail(user.email);
          setSavedDriveEmail(user.email);
          void refreshDriveBoards(cli);
          return;
        } catch {
          clearCachedAccessToken();
        }
      }

      // No valid cached token — if user previously signed in, try silent background renewal once
      const hint = getSavedDriveEmail();
      const cid = getSavedClientId();
      if (!hint || !cid) return;
      const renewed = await trySilentDriveRefresh(cid, hint);
      if (!renewed || cancelled) return;
      const cli = new WebDriveClient(renewed.token);
      try {
        const user = await cli.getUserInfo();
        if (cancelled) return;
        setDriveClient(cli);
        setDriveUser(user);
        setTokenExpiresAt(renewed.expiresAt);
        saveDriveEmail(user.email);
        setSavedDriveEmail(user.email);
        void refreshDriveBoards(cli);
      } catch {
        clearCachedAccessToken();
      }
    };
    void restoreSession();
    return () => {
      cancelled = true;
    };
  }, []);

  // Proactive background auto-renewal ~5 minutes before token expiry while tab stays open
  // and immediately on tab focus if the laptop woke up close to expiry
  useEffect(() => {
    if (!driveClient || !tokenExpiresAt) return;
    const delayMs = Math.max(15_000, tokenExpiresAt - Date.now() - TOKEN_PROACTIVE_REFRESH_LEAD_MS);
    const timer = window.setTimeout(() => {
      void renewDriveClientSilently();
    }, delayMs);

    const onVisibilityChange = () => {
      if (document.visibilityState !== 'visible') return;
      if (tokenExpiresAt - Date.now() <= TOKEN_PROACTIVE_REFRESH_LEAD_MS + 60_000) {
        void renewDriveClientSilently();
      }
    };
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [driveClient, tokenExpiresAt, renewDriveClientSilently]);

  // Keep Google Drive auth synchronized across multiple open ArchBoard Web tabs
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== LS_TOKEN_KEY) return;
      const info = getCachedAccessTokenInfo();
      if (!info) {
        setDriveClient(null);
        setDriveUser(null);
        setTokenExpiresAt(null);
        setSavedDriveEmail(getSavedDriveEmail());
        return;
      }
      const cli = new WebDriveClient(info.token);
      setDriveClient(cli);
      setTokenExpiresAt(info.expiresAt);
      void cli
        .getUserInfo()
        .then((user) => {
          setDriveUser(user);
          saveDriveEmail(user.email);
          setSavedDriveEmail(user.email);
          void refreshDriveBoards(cli);
        })
        .catch(() => {
          // Ignore transient cross-tab errors
        });
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, [refreshDriveBoards]);

  const handleConnectDrive = useCallback(
    async (forceAccountPicker = false) => {
      const cid = clientId.trim() || getSavedClientId();
      if (!cid) {
        setSettingsOpen(true);
        showToast('Paste your Google Web OAuth Client ID in Settings first');
        return;
      }
      try {
        const rememberedEmail = forceAccountPicker ? null : getSavedDriveEmail();
        const { token, expiresAt } = await requestDriveAccessToken(cid, {
          prompt: rememberedEmail ? '' : 'select_account',
          loginHint: rememberedEmail || undefined,
        });
        const cli = new WebDriveClient(token);
        const user = await cli.getUserInfo();
        saveDriveEmail(user.email);
        setSavedDriveEmail(user.email);
        setTokenExpiresAt(expiresAt);
        setDriveClient(cli);
        setDriveUser(user);
        showToast(`Connected Google Drive (${user.email})`);
        await refreshDriveBoards(cli);
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Google Drive sign-in failed');
      }
    },
    [clientId, refreshDriveBoards, showToast],
  );

  const handleDisconnectDrive = useCallback(() => {
    const token = getCachedAccessToken();
    if (token) revokeDriveAccessToken(token);
    else {
      clearCachedAccessToken();
      clearSavedDriveEmail();
    }
    setDriveClient(null);
    setDriveUser(null);
    setSavedDriveEmail(null);
    setTokenExpiresAt(null);
    setDriveRootId(null);
    setDriveBoards([]);
    showToast('Disconnected from Google Drive');
  }, [showToast]);

  const activeBoard = useMemo(
    () => openTabs.find((t) => t.id === activeTabId) || null,
    [openTabs, activeTabId],
  );

  const selectedItems = useMemo(() => {
    if (!activeBoard) return [];
    return activeBoard.doc.items.filter((i) => !i.deleted && selectedIds.has(i.id));
  }, [activeBoard, selectedIds]);

  const hasMindmapConnections = useMemo(() => {
    if (!activeBoard || !selectedIds.size) return false;
    return selectionHasMindmapConnections(activeBoard.doc, selectedIds);
  }, [activeBoard, selectedIds]);

  const findMatches = useMemo(() => {
    if (!activeBoard || !findOpen) return [];
    return findMatchesInDocument(activeBoard.doc, findQuery);
  }, [activeBoard, findOpen, findQuery]);

  // Helper to update a tab record in memory + IndexedDB (keeps openTabsRef synchronously fresh)
  const persistRecord = useCallback((updated: StoredBoardRecord) => {
    openTabsRef.current = openTabsRef.current.map((t) => (t.id === updated.id ? updated : t));
    setOpenTabs((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
    setStoredBoards((prev) => {
      const exists = prev.some((r) => r.id === updated.id);
      const next = exists ? prev.map((r) => (r.id === updated.id ? updated : r)) : [updated, ...prev];
      return next.sort((a, b) => (b.doc.updated_at || '').localeCompare(a.doc.updated_at || ''));
    });
    void saveStoredBoard(updated);
  }, []);

  // Two-Way Sync for a Google Drive tab (guarded against stale async overwrites & inline typing!)
  const syncTabNowRef = useRef<(tabId?: string, silent?: boolean) => Promise<void>>(async () => {});
  const scheduleDriveSync = useCallback((tabId: string) => {
    if (syncTimerRef.current) window.clearTimeout(syncTimerRef.current);
    syncTimerRef.current = window.setTimeout(() => {
      void syncTabNowRef.current(tabId, true);
    }, 1200);
  }, []);

  const syncTabNow = useCallback(
    async (tabId?: string, silent = false) => {
      const tid = tabId ?? activeTabIdRef.current;
      const tab = openTabsRef.current.find((t) => t.id === tid);
      if (!tab || tab.source !== 'drive' || !tab.driveFolderId || !driveClient) return;
      // Never run a background poll/sync while the user is actively typing inline!
      if (silent && isInlineEditingRef.current) {
        if (tab.dirty) pendingResyncTabsRef.current.add(tid);
        return;
      }
      if (syncingRef.current) {
        if (tab.dirty || !silent) pendingResyncTabsRef.current.add(tid);
        return;
      }
      syncingRef.current = true;
      pendingResyncTabsRef.current.delete(tid);
      const startVer = editVersionRef.current.get(tid) ?? 0;

      if (!silent || tab.dirty) {
        setSyncStatuses((prev) => ({ ...prev, [tid]: 'syncing' }));
      }

      try {
        const thumb =
          tab.dirty && tid === activeTabIdRef.current
            ? canvasRef.current?.captureThumbnail()
            : undefined;
        const result = await driveClient.syncBoardTwoWay({
          boardFolderId: tab.driveFolderId,
          localDoc: tab.doc,
          baseDoc: tab.baseDoc,
          existingFileId: tab.driveBoardFileId,
          lastKnownModifiedTime: tab.remoteModifiedTime,
          localDirty: Boolean(tab.dirty),
          thumbnailDataUrl: thumb,
        });

        const latestTab = openTabsRef.current.find((t) => t.id === tid);
        const latestVer = editVersionRef.current.get(tid) ?? 0;
        const editedDuringSync = latestVer !== startVer || isInlineEditingRef.current;

        if (result.unchanged) {
          if (!editedDuringSync && !latestTab?.dirty) {
            setSyncStatuses((prev) => ({ ...prev, [tid]: 'synced' }));
          }
          if (!silent) showToast('Already up to date');
          return;
        }

        if (!latestTab) return;

        if (editedDuringSync) {
          // User typed or edited while the network request was in flight!
          // NEVER overwrite latestTab.doc with the older pre-edit snapshot.
          const preservedRec: StoredBoardRecord = {
            ...latestTab,
            baseDoc: result.baseDoc,
            driveBoardFileId: result.fileId,
            remoteModifiedTime: result.modifiedTime,
            lastSyncedAt: utcNowIso(),
            dirty: true,
          };
          persistRecord(preservedRec);
          setSyncStatuses((prev) => ({ ...prev, [tid]: 'dirty' }));
          pendingResyncTabsRef.current.add(tid);
          return;
        }

        const nextRec: StoredBoardRecord = {
          ...latestTab,
          doc: result.mergedDoc,
          baseDoc: result.baseDoc,
          driveBoardFileId: result.fileId,
          remoteModifiedTime: result.modifiedTime,
          thumbnailDataUrl: thumb || latestTab.thumbnailDataUrl,
          lastSyncedAt: utcNowIso(),
          dirty: false,
        };
        persistRecord(nextRec);
        setSyncStatuses((prev) => ({ ...prev, [tid]: 'synced' }));
        if (!silent) {
          showToast(result.pulledChanges ? 'Synced & merged remote changes' : 'Synced with Google Drive');
        }
      } catch (err) {
        if (err instanceof DriveAuthExpiredError) {
          const freshCli = await renewDriveClientSilently();
          if (freshCli) {
            pendingResyncTabsRef.current.add(tid);
            setSyncStatuses((prev) => ({ ...prev, [tid]: 'dirty' }));
          } else {
            setSyncStatuses((prev) => ({ ...prev, [tid]: 'error' }));
            clearCachedAccessToken();
            setDriveClient(null);
            setDriveUser(null);
            setTokenExpiresAt(null);
            showToast('Google Drive session expired — click Connect Drive to reconnect');
          }
        } else {
          setSyncStatuses((prev) => ({ ...prev, [tid]: 'error' }));
          if (!silent) {
            showToast(err instanceof Error ? err.message : 'Drive sync failed');
          }
        }
      } finally {
        syncingRef.current = false;
        if (pendingResyncTabsRef.current.has(tid) && !isInlineEditingRef.current) {
          pendingResyncTabsRef.current.delete(tid);
          scheduleDriveSync(tid);
        }
      }
    },
    [driveClient, persistRecord, renewDriveClientSilently, scheduleDriveSync, showToast],
  );
  syncTabNowRef.current = syncTabNow;

  // Lightweight background remote pull every 8s (1 tiny metadata call when unchanged)
  useEffect(() => {
    if (!activeBoard || activeBoard.source !== 'drive' || !driveClient) return;
    const interval = window.setInterval(() => {
      if (!isInlineEditingRef.current) {
        void syncTabNow(activeBoard.id, true);
      }
    }, 8_000);
    return () => window.clearInterval(interval);
  }, [activeBoard?.id, activeBoard?.source, driveClient, syncTabNow]);

  // Live (uncommitted) document update during dragging/drawing/typing
  const handleLiveDocChange = useCallback(
    (nextDoc: BoardDocument) => {
      const tid = activeTabIdRef.current;
      bumpEditVersion(tid);
      openTabsRef.current = openTabsRef.current.map((t) => (t.id === tid ? { ...t, doc: nextDoc } : t));
      setOpenTabs((prev) => prev.map((t) => (t.id === tid ? { ...t, doc: nextDoc } : t)));
    },
    [bumpEditVersion],
  );

  // Committed document mutation with Undo history + persistence + scheduled sync
  const handleCommitDoc = useCallback(
    (nextDoc: BoardDocument) => {
      const tid = activeTabIdRef.current;
      const curTab = openTabsRef.current.find((t) => t.id === tid);
      if (!curTab) return;

      bumpEditVersion(tid);
      setHistories((prev) => {
        const h = prev[tid] ?? { past: [], future: [] };
        const past = [...h.past.slice(-49), cloneDocument(curTab.doc)];
        return { ...prev, [tid]: { past, future: [] } };
      });

      const thumb = canvasRef.current?.captureThumbnail() || curTab.thumbnailDataUrl;
      const updated: StoredBoardRecord = {
        ...curTab,
        doc: nextDoc,
        thumbnailDataUrl: thumb,
        dirty: curTab.source === 'drive',
      };
      persistRecord(updated);
      if (curTab.source === 'drive') {
        setSyncStatuses((prev) => ({ ...prev, [tid]: 'dirty' }));
        scheduleDriveSync(tid);
      }
    },
    [bumpEditVersion, persistRecord, scheduleDriveSync],
  );

  const handleUndo = useCallback(() => {
    const tid = activeTabIdRef.current;
    const curTab = openTabsRef.current.find((t) => t.id === tid);
    const h = histories[tid];
    if (!curTab || !h || h.past.length === 0) return;

    bumpEditVersion(tid);
    const previous = h.past[h.past.length - 1];
    setHistories((prev) => ({
      ...prev,
      [tid]: {
        past: h.past.slice(0, -1),
        future: [cloneDocument(curTab.doc), ...h.future.slice(0, 49)],
      },
    }));
    const updated: StoredBoardRecord = {
      ...curTab,
      doc: previous,
      dirty: curTab.source === 'drive',
    };
    persistRecord(updated);
    if (curTab.source === 'drive') {
      setSyncStatuses((prev) => ({ ...prev, [tid]: 'dirty' }));
      scheduleDriveSync(tid);
    }
  }, [bumpEditVersion, histories, persistRecord, scheduleDriveSync]);

  const handleRedo = useCallback(() => {
    const tid = activeTabIdRef.current;
    const curTab = openTabsRef.current.find((t) => t.id === tid);
    const h = histories[tid];
    if (!curTab || !h || h.future.length === 0) return;

    bumpEditVersion(tid);
    const next = h.future[0];
    setHistories((prev) => ({
      ...prev,
      [tid]: {
        past: [...h.past.slice(-49), cloneDocument(curTab.doc)],
        future: h.future.slice(1),
      },
    }));
    const updated: StoredBoardRecord = {
      ...curTab,
      doc: next,
      dirty: curTab.source === 'drive',
    };
    persistRecord(updated);
    if (curTab.source === 'drive') {
      setSyncStatuses((prev) => ({ ...prev, [tid]: 'dirty' }));
      scheduleDriveSync(tid);
    }
  }, [bumpEditVersion, histories, persistRecord, scheduleDriveSync]);

  // Create New Board (Local or Google Drive)
  const handleCreateBoard = useCallback(
    async (name: string, target: 'local' | 'drive', background: string) => {
      const doc = createEmptyDocument(name, background);

      if (target === 'drive') {
        if (!driveClient) {
          showToast('Connect Google Drive first to create a cloud board');
          setSettingsOpen(true);
          return;
        }
        try {
          let rootId = driveRootId;
          if (!rootId) {
            const root = await driveClient.ensureDefaultRootFolder('ArchBoard');
            rootId = root.fileId;
            setDriveRootId(rootId);
          }
          const folder = await driveClient.createBoardFolder(name, rootId);
          const uploaded = await driveClient.uploadBoardJson(folder.fileId, doc);
          const rec: StoredBoardRecord = {
            id: `drive:${folder.fileId}`,
            source: 'drive',
            driveFolderId: folder.fileId,
            driveBoardFileId: uploaded.fileId,
            remoteModifiedTime: uploaded.modifiedTime,
            doc,
            baseDoc: cloneDocument(doc),
            lastSyncedAt: utcNowIso(),
            dirty: false,
          };
          await saveStoredBoard(rec);
          setStoredBoards((prev) => [rec, ...prev]);
          setOpenTabs((prev) => [...prev, rec]);
          setActiveTabId(rec.id);
          setSyncStatuses((prev) => ({ ...prev, [rec.id]: 'synced' }));
          setSelectedIds(new Set());
          void refreshDriveBoards();
          showToast(`Created "${name}" on Google Drive`);
        } catch (err) {
          showToast(err instanceof Error ? err.message : 'Failed to create Drive board');
        }
        return;
      }

      const rec: StoredBoardRecord = { id: doc.board_id, source: 'local', doc };
      await saveStoredBoard(rec);
      setStoredBoards((prev) => [rec, ...prev]);
      setOpenTabs((prev) => [...prev, rec]);
      setActiveTabId(rec.id);
      setSelectedIds(new Set());
      showToast(`Created local board "${name}"`);
    },
    [driveClient, driveRootId, refreshDriveBoards, showToast],
  );

  const handleOpenLocalBoard = useCallback((rec: StoredBoardRecord) => {
    setOpenTabs((prev) => (prev.some((t) => t.id === rec.id) ? prev : [...prev, rec]));
    setActiveTabId(rec.id);
    setSelectedIds(new Set());
    setFindOpen(false);
  }, []);

  const handleOpenDriveBoard = useCallback(
    async (entry: DriveEntry) => {
      const tabId = `drive:${entry.fileId}`;
      const existingOpen = openTabsRef.current.find((t) => t.id === tabId);
      if (existingOpen) {
        setActiveTabId(tabId);
        return;
      }
      if (!driveClient) {
        showToast('Connect Google Drive first');
        return;
      }
      showToast(`Opening "${entry.displayName}" from Google Drive...`);
      try {
        const pkg = await driveClient.downloadBoardPackage(entry.fileId, entry.displayName);
        const rec: StoredBoardRecord = {
          id: tabId,
          source: 'drive',
          driveFolderId: entry.fileId,
          driveBoardFileId: pkg.fileId ?? undefined,
          remoteModifiedTime: pkg.modifiedTime,
          doc: pkg.doc,
          baseDoc: cloneDocument(pkg.doc),
          thumbnailDataUrl: pkg.thumbnailDataUrl || entry.thumbnailDataUrl,
          lastSyncedAt: utcNowIso(),
          dirty: false,
        };
        await saveStoredBoard(rec);
        setOpenTabs((prev) => [...prev, rec]);
        setActiveTabId(tabId);
        setSyncStatuses((prev) => ({ ...prev, [tabId]: 'synced' }));
        setSelectedIds(new Set());
        setFindOpen(false);
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Failed to open Drive board');
      }
    },
    [driveClient, showToast],
  );

  const handleUploadLocalToDrive = useCallback(
    async (rec: StoredBoardRecord) => {
      if (!driveClient) {
        showToast('Connect Google Drive first');
        return;
      }
      try {
        let rootId = driveRootId;
        if (!rootId) {
          const root = await driveClient.ensureDefaultRootFolder('ArchBoard');
          rootId = root.fileId;
          setDriveRootId(rootId);
        }
        const folder = await driveClient.createBoardFolder(rec.doc.name, rootId);
        const synced = await driveClient.syncBoardTwoWay({
          boardFolderId: folder.fileId,
          localDoc: rec.doc,
          baseDoc: null,
          userEmail: driveUser?.email,
          thumbnailDataUrl: rec.thumbnailDataUrl,
        });
        const cloudRec: StoredBoardRecord = {
          id: `drive:${folder.fileId}`,
          source: 'drive',
          driveFolderId: folder.fileId,
          driveBoardFileId: synced.fileId,
          remoteModifiedTime: synced.modifiedTime,
          doc: synced.mergedDoc,
          baseDoc: synced.baseDoc,
          thumbnailDataUrl: rec.thumbnailDataUrl,
          lastSyncedAt: utcNowIso(),
          dirty: false,
        };
        await saveStoredBoard(cloudRec);
        await refreshDriveBoards();
        showToast(`Uploaded "${rec.doc.name}" to My Drive / ArchBoard`);
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Upload failed');
      }
    },
    [driveClient, driveRootId, driveUser, refreshDriveBoards, showToast],
  );

  const handleDeleteLocalBoard = useCallback(
    async (rec: StoredBoardRecord) => {
      if (!window.confirm(`Delete local board "${rec.doc.name}"?`)) return;
      await deleteStoredBoard(rec.id);
      setStoredBoards((prev) => prev.filter((r) => r.id !== rec.id));
      setOpenTabs((prev) => prev.filter((t) => t.id !== rec.id));
      if (activeTabIdRef.current === rec.id) setActiveTabId('home');
      showToast(`Deleted "${rec.doc.name}"`);
    },
    [showToast],
  );

  const handleDeleteDriveBoard = useCallback(
    async (entry: DriveEntry) => {
      if (!driveClient) return;
      if (!window.confirm(`Move Google Drive board "${entry.displayName}" to Trash?`)) return;
      try {
        await driveClient.trashFile(entry.fileId);
        const tabId = `drive:${entry.fileId}`;
        await deleteStoredBoard(tabId);
        setDriveBoards((prev) => prev.filter((e) => e.fileId !== entry.fileId));
        setOpenTabs((prev) => prev.filter((t) => t.id !== tabId));
        if (activeTabIdRef.current === tabId) setActiveTabId('home');
        showToast(`Moved "${entry.displayName}" to Google Drive Trash`);
      } catch (err) {
        showToast(err instanceof Error ? err.message : 'Failed to trash board');
      }
    },
    [driveClient, showToast],
  );

  const handleCloseTab = useCallback((id: string) => {
    setOpenTabs((prev) => {
      const idx = prev.findIndex((t) => t.id === id);
      const next = prev.filter((t) => t.id !== id);
      if (activeTabIdRef.current === id) {
        const fallback = next[Math.max(0, idx - 1)]?.id ?? 'home';
        setActiveTabId(fallback);
      }
      return next;
    });
    setSelectedIds(new Set());
  }, []);

  const handleRenameBoard = useCallback(
    async (id: string, newName: string) => {
      const tab = openTabsRef.current.find((t) => t.id === id);
      if (!tab || tab.doc.name === newName) return;
      const nextDoc: BoardDocument = { ...tab.doc, name: newName, updated_at: utcNowIso() };
      persistRecord({ ...tab, doc: nextDoc, dirty: tab.source === 'drive' });
      if (tab.source === 'drive' && tab.driveFolderId && driveClient) {
        try {
          await driveClient.renameBoardFolder(tab.driveFolderId, newName);
          scheduleDriveSync(id);
          void refreshDriveBoards();
        } catch {
          // non-fatal
        }
      }
    },
    [driveClient, persistRecord, refreshDriveBoards, scheduleDriveSync],
  );

  // ContextBar Actions
  const mutateSelected = useCallback(
    (fn: (item: BoardItem) => BoardItem, label: string) => {
      if (!activeBoard || !selectedIds.size) return;
      const now = utcNowIso();
      const nextItems = activeBoard.doc.items.map((it) =>
        selectedIds.has(it.id) && !it.deleted ? { ...fn(it), updated_at: now } : it,
      );
      const synced = updateAttachedConnectors(nextItems, selectedIds);
      handleCommitDoc({ ...activeBoard.doc, updated_at: now, items: synced });
      void label;
    },
    [activeBoard, selectedIds, handleCommitDoc],
  );

  const handleDeleteSelected = useCallback(() => {
    if (!activeBoard || !selectedIds.size) return;
    const now = utcNowIso();
    const nextItems = activeBoard.doc.items.map((it) => {
      if (selectedIds.has(it.id) && !it.locked) {
        return { ...it, deleted: true, updated_at: now };
      }
      // Also softly detach connectors whose endpoint was deleted
      if (it.kind === 'connector' && !it.deleted) {
        const sid = String(it.data.start_item_id ?? '');
        const eid = String(it.data.end_item_id ?? '');
        if (selectedIds.has(sid) || selectedIds.has(eid)) {
          return {
            ...it,
            data: {
              ...it.data,
              start_item_id: selectedIds.has(sid) ? '' : sid,
              end_item_id: selectedIds.has(eid) ? '' : eid,
            },
            updated_at: now,
          };
        }
      }
      return it;
    });
    handleCommitDoc({ ...activeBoard.doc, updated_at: now, items: nextItems });
    setSelectedIds(new Set());
  }, [activeBoard, selectedIds, handleCommitDoc]);

  const handleDuplicateSelected = useCallback(() => {
    if (!activeBoard || !selectedIds.size) return;
    const toDup = activeBoard.doc.items.filter((i) => !i.deleted && selectedIds.has(i.id));
    if (!toDup.length) return;
    const baseZ = nextZIndex(activeBoard.doc);
    const connZ = connectorZIndex(activeBoard.doc);
    const idMap = new Map<string, string>();
    const clones = toDup.map((it, idx) => {
      const c = cloneItem(it, { newUuid: true, dx: 28, dy: 28 });
      idMap.set(it.id, c.id);
      c.z_index = it.kind === 'connector' ? connZ : baseZ + idx;
      return c;
    });
    for (const c of clones) {
      if (c.kind === 'connector') {
        const origS = String(c.data.start_item_id ?? '');
        const origE = String(c.data.end_item_id ?? '');
        c.data = {
          ...c.data,
          start_item_id: idMap.get(origS) ?? '',
          end_item_id: idMap.get(origE) ?? '',
        };
      }
    }
    const cloneIds = new Set(clones.map((c) => c.id));
    const mergedItems = updateAttachedConnectors([...activeBoard.doc.items, ...clones], cloneIds);
    handleCommitDoc({
      ...activeBoard.doc,
      updated_at: utcNowIso(),
      items: mergedItems,
    });
    setSelectedIds(cloneIds);
  }, [activeBoard, selectedIds, handleCommitDoc]);

  const handleQuickAlign = useCallback(
    (mode: 'left' | 'center_x' | 'right' | 'top' | 'center_y' | 'bottom' | 'match_width') => {
      if (!activeBoard) return;
      const targets = activeBoard.doc.items.filter(
        (i) => !i.deleted && !i.locked && selectedIds.has(i.id) && i.kind !== 'connector',
      );
      if (targets.length < 2) return;
      const now = utcNowIso();
      const map = new Map<string, BoardItem>();

      if (mode === 'match_width') {
        const maxW = Math.max(...targets.map((t) => t.width));
        for (const t of targets) {
          const updated: BoardItem = { ...t, width: maxW, updated_at: now, data: { ...t.data } };
          if (t.kind === 'text') {
            updated.data.fixed_width = true;
            const dims = computeTextboxWrappedSize(
              String(t.data.text ?? ''),
              Number(t.data.font_size ?? 18),
              maxW,
              Boolean(t.data.bold),
              Boolean(t.data.italic),
            );
            updated.width = dims.w;
            updated.height = dims.h;
          }
          map.set(t.id, updated);
        }
      } else if (mode === 'left' || mode === 'center_x' || mode === 'right') {
        const sorted = [...targets].sort((a, b) => a.y - b.y);
        const rects = sorted.map((t) => itemBoundingRect(t));
        const anchorX =
          mode === 'left'
            ? Math.min(...rects.map((r) => r.x))
            : mode === 'right'
              ? Math.max(...rects.map((r) => r.x + r.w))
              : rects.reduce((s, r) => s + r.x + r.w * 0.5, 0) / rects.length;
        let curY = rects[0].y;
        sorted.forEach((t, idx) => {
          const r = rects[idx];
          const nx =
            mode === 'left' ? anchorX : mode === 'right' ? anchorX - r.w : anchorX - r.w * 0.5;
          map.set(t.id, { ...t, x: Math.round(nx), y: Math.round(curY), updated_at: now });
          curY += r.h + 24;
        });
      } else {
        const sorted = [...targets].sort((a, b) => a.x - b.x);
        const rects = sorted.map((t) => itemBoundingRect(t));
        const anchorY =
          mode === 'top'
            ? Math.min(...rects.map((r) => r.y))
            : mode === 'bottom'
              ? Math.max(...rects.map((r) => r.y + r.h))
              : rects.reduce((s, r) => s + r.y + r.h * 0.5, 0) / rects.length;
        let curX = rects[0].x;
        sorted.forEach((t, idx) => {
          const r = rects[idx];
          const ny =
            mode === 'top' ? anchorY : mode === 'bottom' ? anchorY - r.h : anchorY - r.h * 0.5;
          map.set(t.id, { ...t, x: Math.round(curX), y: Math.round(ny), updated_at: now });
          curX += r.w + 24;
        });
      }

      const nextItems = activeBoard.doc.items.map((it) => map.get(it.id) ?? it);
      const synced = updateAttachedConnectors(nextItems, new Set(map.keys()));
      handleCommitDoc({ ...activeBoard.doc, updated_at: now, items: synced });
    },
    [activeBoard, selectedIds, handleCommitDoc],
  );

  const handleArrangeMindmap = useCallback(
    (direction: 'lr' | 'tb') => {
      if (!activeBoard || !selectedIds.size) return;
      const res = arrangeMindmapLayout(activeBoard.doc, selectedIds, direction);
      if (!res.changed) return;
      const synced = updateAttachedConnectors(res.items, res.movedIds);
      handleCommitDoc({ ...activeBoard.doc, updated_at: utcNowIso(), items: synced });
      showToast(direction === 'lr' ? 'Arranged Mindmap (Left → Right)' : 'Arranged Mindmap (Top → Bottom)');
    },
    [activeBoard, selectedIds, handleCommitDoc, showToast],
  );

  // Global Keyboard Shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing =
        target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable);

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f' && activeTabIdRef.current !== 'home') {
        e.preventDefault();
        setFindOpen(true);
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'n') {
        e.preventDefault();
        setNewBoardOpen(true);
        return;
      }
      if (typing) return;

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) handleRedo();
        else handleUndo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        handleRedo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'd') {
        e.preventDefault();
        handleDuplicateSelected();
        return;
      }
      if (e.key === 'Delete' || e.key === 'Backspace') {
        if (selectedIds.size > 0) {
          e.preventDefault();
          handleDeleteSelected();
        }
        return;
      }

      if (!e.ctrlKey && !e.metaKey && !e.altKey) {
        const keyMap: Record<string, ToolId> = {
          v: 'select',
          h: 'pan',
          p: 'pen',
          m: 'highlighter',
          e: 'eraser',
          s: 'sticky',
          t: 'text',
          r: 'rect',
          o: 'ellipse',
          a: 'arrow',
          c: 'connector',
          k: 'callout',
          u: 'revcloud',
          f: 'frame',
        };
        const mapped = keyMap[e.key.toLowerCase()];
        if (mapped && activeTabIdRef.current !== 'home') {
          setTool(mapped);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [handleUndo, handleRedo, handleDuplicateSelected, handleDeleteSelected, selectedIds]);

  // Step through Find Matches with auto-zoom
  const stepFind = useCallback(
    (delta: number) => {
      if (!findMatches.length) return;
      const nextIdx = (activeFindIdx + delta + findMatches.length) % findMatches.length;
      setActiveFindIdx(nextIdx);
      canvasRef.current?.zoomToRect(findMatches[nextIdx].rect);
    },
    [findMatches, activeFindIdx],
  );

  useEffect(() => {
    if (findOpen && findMatches.length > 0) {
      const idx = Math.min(activeFindIdx, findMatches.length - 1);
      setActiveFindIdx(idx);
      canvasRef.current?.zoomToRect(findMatches[idx].rect);
    }
  }, [findQuery, findOpen]);

  const activeHistory = activeBoard ? histories[activeBoard.id] : undefined;

  return (
    <div className="app-shell">
      <TopTabBar
        openTabs={openTabs}
        activeTabId={activeTabId}
        onSelectTab={(id) => {
          setActiveTabId(id);
          setSelectedIds(new Set());
          setFindOpen(false);
        }}
        onCloseTab={handleCloseTab}
        onNewBoard={() => setNewBoardOpen(true)}
        onRenameBoard={handleRenameBoard}
        darkMode={darkMode}
        onToggleTheme={() => setDarkMode((d) => !d)}
        onOpenSettings={() => setSettingsOpen(true)}
        driveUser={driveUser}
        onConnectDrive={() => void handleConnectDrive()}
      />

      <div className="workspace-outer">
        <div className="workspace-frame">
          {activeTabId === 'home' || !activeBoard ? (
            <HomeView
              localBoards={storedBoards}
              driveBoards={driveBoards}
              driveUser={driveUser}
              savedDriveEmail={savedDriveEmail}
              driveLoading={driveLoading}
              onCreateBoard={() => setNewBoardOpen(true)}
              onOpenLocalBoard={handleOpenLocalBoard}
              onDeleteLocalBoard={(r) => void handleDeleteLocalBoard(r)}
              onUploadLocalToDrive={(r) => void handleUploadLocalToDrive(r)}
              onOpenDriveBoard={(e) => void handleOpenDriveBoard(e)}
              onDeleteDriveBoard={(e) => void handleDeleteDriveBoard(e)}
              onRefreshDrive={() => void refreshDriveBoards()}
              onConnectDrive={() => void handleConnectDrive()}
            />
          ) : (
            <>
              <InfiniteCanvas
                ref={canvasRef}
                doc={activeBoard.doc}
                tool={tool}
                onToolChange={setTool}
                strokeColor={strokeColor}
                strokeWidth={strokeWidth}
                selectedIds={selectedIds}
                onSelectionChange={setSelectedIds}
                onCommitDoc={handleCommitDoc}
                onLiveDocChange={handleLiveDocChange}
                findMatches={findMatches}
                activeFindIndex={activeFindIdx}
                onZoomChanged={setZoom}
                onStatusToast={showToast}
                onInlineEditingChange={(editing) => {
                  isInlineEditingRef.current = editing;
                  if (!editing) {
                    setInlineStyleState(null);
                    const tid = activeTabIdRef.current;
                    if (pendingResyncTabsRef.current.has(tid)) {
                      pendingResyncTabsRef.current.delete(tid);
                      scheduleDriveSync(tid);
                    }
                  }
                }}
                onInlineStyleStateChange={setInlineStyleState}
              />

              <ContextBar
                selectedItems={selectedItems}
                inlineStyleState={inlineStyleState}
                onChangeColor={(hex) =>
                  mutateSelected((it) => {
                    const d = { ...it.data };
                    if (it.kind === 'stroke') d.color = hex;
                    else if (it.kind === 'frame') d.border_color = hex;
                    else if (it.kind !== 'text' && it.kind !== 'sticky') d.stroke_color = hex;
                    return { ...it, data: d };
                  }, 'Change Color')
                }
                onChangeFill={(hex) =>
                  mutateSelected((it) => {
                    const d = { ...it.data };
                    if (it.kind === 'sticky' || it.kind === 'frame') d.bg_color = hex;
                    else d.fill_color = hex;
                    return { ...it, data: d };
                  }, 'Change Fill')
                }
                onChangeTextColor={(hex) =>
                  mutateSelected((it) => {
                    const d = { ...it.data };
                    if (it.kind === 'text') d.color = hex;
                    else if (
                      it.kind === 'sticky' ||
                      it.kind === 'callout' ||
                      (it.kind === 'shape' && ['rect', 'ellipse'].includes(String(it.data.shape_type ?? 'rect')))
                    ) {
                      d.text_color = hex;
                    }
                    return { ...it, data: d };
                  }, 'Change Text Color')
                }
                onChangeFontSize={(val) =>
                  mutateSelected((it) => {
                    const d: Record<string, unknown> = { ...it.data, font_size: val };
                    const isBold = Boolean(it.data.bold);
                    const isItalic = Boolean(it.data.italic);
                    const isTw = Boolean(it.data.typewriter);
                    if (it.kind === 'text') {
                      const txt = String(it.data.text ?? '');
                      const dims = it.data.fixed_width
                        ? computeTextboxWrappedSize(txt, val, it.width, isBold, isItalic, 48, 34, isTw)
                        : computeTextboxAutofitSize(txt, val, isBold, isItalic, 64, 34, isTw);
                      return { ...it, width: dims.w, height: dims.h, data: d };
                    }
                    if (it.kind === 'shape' && ['rect', 'ellipse'].includes(String(it.data.shape_type ?? 'rect'))) {
                      d.font_size_manual = true;
                      const txt = String(it.data.text ?? '');
                      if (txt.trim()) {
                        const stype = String(it.data.shape_type ?? 'rect');
                        const dims = computeShapeAutofitSize(txt, val, it.width, it.height, stype, isBold, isTw);
                        const cx = it.x + it.width * 0.5;
                        const cy = it.y + it.height * 0.5;
                        d.text_ref_w = dims.w;
                        d.text_ref_h = dims.h;
                        return {
                          ...it,
                          x: Math.round((cx - dims.w * 0.5) * 10) / 10,
                          y: Math.round((cy - dims.h * 0.5) * 10) / 10,
                          width: dims.w,
                          height: dims.h,
                          data: d,
                        };
                      }
                    }
                    if (it.kind === 'sticky') {
                      const nextH = computeStickyAutofitHeight(
                        String(it.data.text ?? ''),
                        val,
                        it.width,
                        Math.max(180, it.height),
                        isBold,
                        isTw,
                      );
                      return { ...it, height: nextH, data: d };
                    }
                    return { ...it, data: d };
                  }, 'Change Font Size')
                }
                onToggleTextStyle={(styleKey) => {
                  if (canvasRef.current?.applyInlineTextStyle(styleKey)) return;
                  const textTargets = selectedItems.filter(
                    (i) =>
                      !i.locked &&
                      (i.kind === 'text' ||
                        i.kind === 'sticky' ||
                        i.kind === 'callout' ||
                        (i.kind === 'shape' && ['rect', 'ellipse'].includes(String(i.data.shape_type ?? 'rect')))),
                  );
                  if (!textTargets.length) return;
                  const nextVal = !Boolean(textTargets[0].data[styleKey]);
                  const label =
                    styleKey === 'bold'
                      ? 'Toggle Bold'
                      : styleKey === 'underline'
                        ? 'Toggle Underline'
                        : 'Toggle Typewriter';
                  mutateSelected((it) => {
                    const isTextBearing =
                      it.kind === 'text' ||
                      it.kind === 'sticky' ||
                      it.kind === 'callout' ||
                      (it.kind === 'shape' && ['rect', 'ellipse'].includes(String(it.data.shape_type ?? 'rect')));
                    if (!isTextBearing) return it;
                    const d: Record<string, unknown> = { ...it.data, [styleKey]: nextVal };
                    const existingRuns = Array.isArray(it.data.text_runs) ? it.data.text_runs : [];
                    if (existingRuns.length > 0) {
                      const cleaned = stripRunAttribute(existingRuns, styleKey);
                      if (cleaned.length > 0) d.text_runs = cleaned;
                      else delete d.text_runs;
                    }
                    const isBold = Boolean(d.bold);
                    const isItalic = Boolean(d.italic);
                    const isTw = Boolean(d.typewriter);
                    if (styleKey === 'bold' || styleKey === 'typewriter') {
                      if (it.kind === 'text') {
                        const txt = String(it.data.text ?? '');
                        const fs = Number(it.data.font_size ?? 18);
                        const dims = it.data.fixed_width
                          ? computeTextboxWrappedSize(txt, fs, it.width, isBold, isItalic, 48, 34, isTw)
                          : computeTextboxAutofitSize(txt, fs, isBold, isItalic, 64, 34, isTw);
                        return { ...it, width: dims.w, height: dims.h, data: d };
                      }
                      if (it.kind === 'sticky') {
                        const fs = Number(it.data.font_size ?? 14);
                        const nextH = computeStickyAutofitHeight(
                          String(it.data.text ?? ''),
                          fs,
                          it.width,
                          Math.max(180, it.height),
                          isBold,
                          isTw,
                        );
                        return { ...it, height: nextH, data: d };
                      }
                      if (it.kind === 'shape' && ['rect', 'ellipse'].includes(String(it.data.shape_type ?? 'rect'))) {
                        const txt = String(it.data.text ?? '');
                        if (txt.trim()) {
                          const stype = String(it.data.shape_type ?? 'rect');
                          const fs = Number(it.data.font_size ?? 14);
                          const dims = it.data.font_size_manual
                            ? computeShapeFitToTextAtWidth(txt, fs, it.width, stype, 72, 40, isBold, isTw)
                            : computeShapeAutofitSize(txt, fs, it.width, it.height, stype, isBold, isTw);
                          const cx = it.x + it.width * 0.5;
                          const cy = it.y + it.height * 0.5;
                          d.text_ref_w = dims.w;
                          d.text_ref_h = dims.h;
                          return {
                            ...it,
                            x: Math.round((cx - dims.w * 0.5) * 10) / 10,
                            y: Math.round((cy - dims.h * 0.5) * 10) / 10,
                            width: dims.w,
                            height: dims.h,
                            data: d,
                          };
                        }
                      }
                    }
                    return { ...it, data: d };
                  }, label);
                }}
                onChangeTextAlign={(align: TextAlignMode) =>
                  mutateSelected((it) => {
                    const d: Record<string, unknown> = { ...it.data, text_align: align };
                    if (it.kind === 'text') d.align = align;
                    return { ...it, data: d };
                  }, 'Change Text Align')
                }
                onFitFrameToText={() =>
                  mutateSelected((it) => {
                    const txt = String(it.data.text ?? '');
                    if (!txt.trim()) return it;
                    const isBold = Boolean(it.data.bold);
                    const isItalic = Boolean(it.data.italic);
                    const isTw = Boolean(it.data.typewriter);
                    if (it.kind === 'text') {
                      const fs = Number(it.data.font_size ?? 18);
                      const dims = computeTextboxAutofitSize(txt, fs, isBold, isItalic, 64, 34, isTw);
                      const d = { ...it.data };
                      delete d.fixed_width;
                      return { ...it, width: dims.w, height: dims.h, data: d };
                    }
                    if (it.kind === 'shape' && ['rect', 'ellipse'].includes(String(it.data.shape_type ?? 'rect'))) {
                      const stype = String(it.data.shape_type ?? 'rect');
                      const fs = resolveShapeFontSize(it);
                      const dims = computeShapeFitToTextAtWidth(txt, fs, it.width, stype, 72, 40, isBold, isTw);
                      const cx = it.x + it.width * 0.5;
                      const cy = it.y + it.height * 0.5;
                      return {
                        ...it,
                        x: Math.round((cx - dims.w * 0.5) * 10) / 10,
                        y: Math.round((cy - dims.h * 0.5) * 10) / 10,
                        width: dims.w,
                        height: dims.h,
                        data: { ...it.data, font_size: fs, font_size_manual: true, text_ref_w: dims.w, text_ref_h: dims.h },
                      };
                    }
                    return it;
                  }, 'Fit Frame to Text')
                }
                onChangeOpacity={(op) => mutateSelected((it) => ({ ...it, opacity: op }), 'Change Opacity')}
                onToggleLock={() => {
                  const nextLock = !selectedItems.every((i) => i.locked);
                  mutateSelected((it) => ({ ...it, locked: nextLock }), 'Toggle Lock');
                }}
                onDuplicate={handleDuplicateSelected}
                onBringToFront={() => {
                  const topZ = nextZIndex(activeBoard.doc);
                  mutateSelected((it) => ({ ...it, z_index: topZ }), 'Bring to Front');
                }}
                onSendToBack={() => {
                  const botZ = minZIndex(activeBoard.doc);
                  mutateSelected((it) => ({ ...it, z_index: botZ }), 'Send to Back');
                }}
                onDelete={handleDeleteSelected}
                onQuickAlign={handleQuickAlign}
                hasMindmapConnections={hasMindmapConnections}
                onArrangeMindmap={handleArrangeMindmap}
              />

              <FindBar
                visible={findOpen}
                query={findQuery}
                onQueryChange={setFindQuery}
                total={findMatches.length}
                activeIdx={activeFindIdx}
                onNext={() => stepFind(1)}
                onPrev={() => stepFind(-1)}
                onClose={() => {
                  setFindOpen(false);
                  setFindQuery('');
                }}
              />

              <BoardTopLeftPill
                canUndo={Boolean(activeHistory?.past.length)}
                canRedo={Boolean(activeHistory?.future.length)}
                onUndo={handleUndo}
                onRedo={handleRedo}
                onSaveNow={() => {
                  if (activeBoard.source === 'drive') {
                    void syncTabNow();
                  } else {
                    persistRecord({ ...activeBoard, doc: { ...activeBoard.doc, updated_at: utcNowIso() } });
                    showToast('Saved locally');
                  }
                }}
                showUploadToDrive={activeBoard.source === 'local' && Boolean(driveUser)}
                onUploadToDrive={() => void handleUploadLocalToDrive(activeBoard)}
                onExportPng={() => {
                  const url = canvasRef.current?.exportPngDataUrl();
                  if (!url) return;
                  const a = document.createElement('a');
                  a.href = url;
                  a.download = `${activeBoard.doc.name}.png`;
                  a.click();
                  showToast('Exported PNG');
                }}
                background={activeBoard.doc.background}
                onChangeBackground={(bg) => {
                  handleCommitDoc({ ...activeBoard.doc, background: bg, updated_at: utcNowIso() });
                }}
              />

              <BoardTopRightPill
                source={activeBoard.source}
                syncStatus={syncStatuses[activeBoard.id] ?? (activeBoard.source === 'drive' ? 'synced' : 'local')}
                onSyncNow={() => void syncTabNow()}
                zoom={zoom}
                onZoomOut={() => canvasRef.current?.stepZoom(1 / 1.2)}
                onResetZoom={() => canvasRef.current?.resetZoom()}
                onZoomIn={() => canvasRef.current?.stepZoom(1.2)}
                onFitToContent={() => canvasRef.current?.fitToContent()}
                onOpenFind={() => setFindOpen(true)}
              />

              <BottomToolbar
                tool={tool}
                onToolChange={setTool}
                strokeColor={strokeColor}
                onStrokeColorChange={setStrokeColor}
                strokeWidth={strokeWidth}
                onStrokeWidthChange={setStrokeWidth}
                onInsertImages={(files) => void canvasRef.current?.insertImageFiles(files)}
              />
            </>
          )}
        </div>
      </div>

      <NewBoardModal
        visible={newBoardOpen}
        driveConnected={Boolean(driveUser)}
        defaultBackground={darkMode ? 'dark_blueprint' : 'dot_grid'}
        onClose={() => setNewBoardOpen(false)}
        onCreate={(n, t, bg) => void handleCreateBoard(n, t, bg)}
      />

      <SettingsModal
        visible={settingsOpen}
        darkMode={darkMode}
        onToggleTheme={() => setDarkMode((d) => !d)}
        activeBackground={activeBoard?.doc.background ?? null}
        onChangeBackground={(bg) => {
          if (!activeBoard) return;
          handleCommitDoc({ ...activeBoard.doc, background: bg, updated_at: utcNowIso() });
        }}
        clientId={clientId}
        onSaveClientId={(cid) => {
          setClientId(cid);
          saveClientId(cid);
          showToast('Saved Web OAuth Client ID');
        }}
        driveUser={driveUser}
        savedDriveEmail={savedDriveEmail}
        tokenExpiresAt={tokenExpiresAt}
        onConnectDrive={() => void handleConnectDrive(false)}
        onSwitchDriveAccount={() => void handleConnectDrive(true)}
        onDisconnectDrive={handleDisconnectDrive}
        hasActiveBoard={Boolean(activeBoard)}
        onExportPng={() => {
          if (!activeBoard) return;
          const url = canvasRef.current?.exportPngDataUrl();
          if (!url) return;
          const a = document.createElement('a');
          a.href = url;
          a.download = `${activeBoard.doc.name}.png`;
          a.click();
          showToast('Exported PNG');
        }}
        onExportJson={() => {
          if (!activeBoard) return;
          const blob = new Blob([JSON.stringify(activeBoard.doc, null, 2)], { type: 'application/json' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = 'board.json';
          a.click();
          URL.revokeObjectURL(url);
          showToast('Downloaded board.json');
        }}
        onImportJson={(file) => {
          void file.text().then(async (txt) => {
            try {
              const doc = normalizeDocument(JSON.parse(txt));
              doc.board_id = newId();
              const rec: StoredBoardRecord = { id: doc.board_id, source: 'local', doc };
              await saveStoredBoard(rec);
              setStoredBoards((prev) => [rec, ...prev]);
              setOpenTabs((prev) => [...prev, rec]);
              setActiveTabId(rec.id);
              setSettingsOpen(false);
              showToast(`Imported "${doc.name}"`);
            } catch {
              showToast('Invalid board.json file');
            }
          });
        }}
        onClose={() => setSettingsOpen(false)}
      />

      {toastMsg && <div className="toast-banner">{toastMsg}</div>}
    </div>
  );
}

export default App;
