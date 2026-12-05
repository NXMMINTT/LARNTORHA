// Version skew guard (5 Dec bug: calls went silent after a deploy). A tab opened before a deploy
// keeps the old JavaScript; its Server Action ids no longer exist on the new server, so every
// action throws 'Server Action "…" was not found on the server' and the call could only say
// sorry. next.config `deploymentId` reloads on the next navigation; this covers a page that stays
// open (the call screen): reload once to get the new build. A reload within 30 s is not repeated,
// so a real server problem cannot loop the page.
const KEY = "ltr_stale_reload_at";

export function isStaleBuild(e: unknown): boolean {
  return (
    e instanceof Error && /was not found on the server|failed-to-find-server-action/.test(e.message)
  );
}

function reloadOnce(): void {
  try {
    const last = Number(sessionStorage.getItem(KEY) ?? 0);
    if (Date.now() - last < 30_000) return;
    sessionStorage.setItem(KEY, String(Date.now()));
  } catch {
    // no sessionStorage (private mode): still reload, the 30 s guard is best effort
  }
  window.location.reload();
}

/** The same Server Action, but a stale build reloads the page (the error is still thrown). */
export function reloadOnStale<A extends unknown[], R>(
  fn: (...args: A) => Promise<R>,
): (...args: A) => Promise<R> {
  return async (...args: A) => {
    try {
      return await fn(...args);
    } catch (e) {
      if (isStaleBuild(e)) reloadOnce();
      throw e;
    }
  };
}
