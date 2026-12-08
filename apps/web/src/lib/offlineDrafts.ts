const DB_NAME = "mentoring_offline_drafts";
const STORE_NAME = "nlp_drafts";
const DB_VERSION = 1;

export interface OfflineNlpDraft {
  weekId: string;
  text: string;
  audioBlob: Blob | null;
  updatedAt: number;
}

function openDraftDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof window === "undefined" || !("indexedDB" in window)) {
      reject(new Error("IndexedDB tidak tersedia"));
      return;
    }
    const req = window.indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "weekId" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("Gagal membuka IndexedDB"));
  });
}

export async function saveOfflineDraft(draft: OfflineNlpDraft): Promise<void> {
  try {
    const db = await openDraftDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).put(draft);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error("Gagal menyimpan draf offline"));
    });
    db.close();
  } catch {
    // Ignore silently when browser restricts IndexedDB
  }
}

export async function loadOfflineDraft(weekId: string): Promise<OfflineNlpDraft | null> {
  try {
    const db = await openDraftDb();
    const record = await new Promise<OfflineNlpDraft | null>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readonly");
      const req = tx.objectStore(STORE_NAME).get(weekId);
      req.onsuccess = () => resolve((req.result as OfflineNlpDraft | undefined) ?? null);
      req.onerror = () => reject(req.error ?? new Error("Gagal membaca draf offline"));
    });
    db.close();
    return record;
  } catch {
    return null;
  }
}

export async function clearOfflineDraft(weekId: string): Promise<void> {
  try {
    const db = await openDraftDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).delete(weekId);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error("Gagal menghapus draf offline"));
    });
    db.close();
  } catch {
    // Ignore silently
  }
}
