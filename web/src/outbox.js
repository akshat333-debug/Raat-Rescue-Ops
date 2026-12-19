// Reports made with no signal wait here (IndexedDB keeps the photo and voice blobs) until they can be sent.
// Each has the case_id the phone chose, so a re-send after a dropped answer is made once by the API.
const open = () => new Promise((ok, fail) => {
  const r = indexedDB.open('rro', 1)
  r.onupgradeneeded = () => r.result.createObjectStore('outbox', { keyPath: 'case_id' })
  r.onsuccess = () => ok(r.result)
  r.onerror = () => fail(r.error)
})

function run(mode, fn) {
  return open().then((db) => new Promise((ok, fail) => {
    const tx = db.transaction('outbox', mode)
    const req = fn(tx.objectStore('outbox'))
    tx.oncomplete = () => ok(req?.result)
    tx.onerror = () => fail(tx.error)
  }))
}

export const keep = (item) => run('readwrite', (s) => s.put(item))
export const waiting = () => run('readonly', (s) => s.getAll()).catch(() => [])
export const drop = (id) => run('readwrite', (s) => s.delete(id))

// a dropped connection, as opposed to the API saying no
export const offline = (e) => e instanceof TypeError || !navigator.onLine
