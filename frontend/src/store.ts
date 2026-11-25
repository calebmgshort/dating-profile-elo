// Links into the credit store and how its prices are shown.
import type { Pack } from "./api";

// Where a link to the store was, so we learn which moment makes people want
// credits. Mirrors STORE_SOURCES in backend/app/store.py.
export type StoreSource = "header" | "allocate_credits" | "karma_test_limit" | "out_of_karma" | "compare";

export function storeLink(from: StoreSource): string {
  return `/store?from=${from}`;
}

export function formatDollars(cents: number): string {
  return cents % 100 === 0 ? `$${cents / 100}` : `$${(cents / 100).toFixed(2)}`;
}

export function pricePerCredit(pack: Pack): string {
  return `$${(pack.price_cents / pack.credits / 100).toFixed(2)}`;
}
