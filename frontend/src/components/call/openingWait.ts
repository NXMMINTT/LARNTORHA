export const OPENING_MAX_WAIT_MS = 3500;

type OpeningWaitResult<T> = { ready: true; value: T } | { ready: false };

export async function waitForOpening<T>(
  work: Promise<T>,
  timeoutMs = OPENING_MAX_WAIT_MS,
): Promise<OpeningWaitResult<T>> {
  return new Promise<OpeningWaitResult<T>>((resolve) => {
    let settled = false;

    const finish = (result: OpeningWaitResult<T>): void => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(result);
    };

    const timer = setTimeout(() => finish({ ready: false }), timeoutMs);

    work.then(
      (value) => finish({ ready: true, value }),
      () => finish({ ready: false }),
    );
  });
}
