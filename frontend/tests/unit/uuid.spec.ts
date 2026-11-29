import { expect, test } from "@playwright/test";

import { generateUUID } from "../../lib/uuid";

const originalCrypto = Object.getOwnPropertyDescriptor(globalThis, "crypto");
const uuidV4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

test.afterEach(() => {
  if (originalCrypto) {
    Object.defineProperty(globalThis, "crypto", originalCrypto);
  } else {
    Reflect.deleteProperty(globalThis, "crypto");
  }
});

test("uses native randomUUID with the crypto receiver when available", () => {
  const expected = "12345678-1234-4234-8234-123456789abc";
  const crypto = {
    randomUUID() {
      expect(this).toBe(crypto);
      return expected;
    },
    getRandomValues() {
      throw new Error("The fallback must not run when randomUUID is available.");
    },
  };
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: crypto });

  expect(generateUUID()).toBe(expected);
  expect(generateUUID()).toMatch(uuidV4);
});

for (const [fill, expected] of [
  [0x00, "00000000-0000-4000-8000-000000000000"],
  [0xff, "ffffffff-ffff-4fff-bfff-ffffffffffff"],
] as const) {
  test(`falls back to secure random bytes and masks v4 bits (${fill})`, () => {
    let calls = 0;
    // HTTP browsers expose getRandomValues but may not expose randomUUID.
    const crypto = {
      getRandomValues(bytes: Uint8Array) {
        expect(this).toBe(crypto);
        expect(bytes).toBeInstanceOf(Uint8Array);
        expect(bytes.byteLength).toBe(16);
        calls += 1;
        return bytes.fill(fill);
      },
    };
    Object.defineProperty(globalThis, "crypto", { configurable: true, value: crypto });

    const uuid = generateUUID();
    expect(uuid).toBe(expected);
    expect(uuid).toMatch(uuidV4);
    expect(calls).toBe(1);
  });
}

test("fails explicitly when no secure randomness is available", () => {
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: undefined });

  expect(() => generateUUID()).toThrow("Secure random number generation is unavailable.");
});
