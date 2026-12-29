/** Exact stock arithmetic. Only bounded metadata crosses into Number. */
export class InputError extends Error {}

export function check(condition: unknown, message: string): asserts condition {
  if (!condition) throw new InputError(message);
}

function gcd(a: bigint, b: bigint): bigint {
  while (b !== 0n) [a, b] = [b, a % b];
  return a < 0n ? -a : a;
}

const componentLimit = 10n ** 512n;

export class Ratio {
  readonly n: bigint;
  readonly d: bigint;

  constructor(n: bigint, d = 1n) {
    check(d > 0n, "denominator must be positive");
    const g = gcd(n, d);
    this.n = n / g;
    this.d = d / g;
  }

  static decimal(text: unknown, name: string, positive = false): Ratio {
    check(typeof text === "string" && text.length <= 74 &&
      /^-?[0-9]+(?:\.[0-9]{1,60})?$/.test(text) &&
      text.replace(/[.-]/g, "").length <= 72,
      name + " must be a decimal string (72 digits, up to 60 fractional)");
    const places = text.split(".")[1]?.length ?? 0;
    const value = new Ratio(BigInt(text.replace(".", "")), 10n ** BigInt(places));
    check(!positive || value.n > 0n, name + " must be positive");
    return value;
  }

  times(other: Ratio): Ratio {
    return new Ratio(this.n * other.n, this.d * other.d);
  }

  scale(count: bigint): Ratio {
    return new Ratio(this.n * count, this.d);
  }

  minus(other: Ratio): Ratio {
    return new Ratio(this.n * other.d - other.n * this.d, this.d * other.d);
  }

  plus(other: Ratio): Ratio {
    return new Ratio(this.n * other.d + other.n * this.d, this.d * other.d);
  }

  toString(): string {
    return this.d === 1n ? String(this.n) : String(this.n) + "/" + this.d;
  }

  fits(): boolean {
    return this.n > -componentLimit && this.n < componentLimit && this.d < componentLimit;
  }

  display(): string {
    const magnitude = (this.n < 0n ? -this.n : this.n) * 100n;
    let cents = magnitude / this.d;
    const twice = 2n * (magnitude % this.d);
    if (twice > this.d || (twice === this.d && cents % 2n === 1n)) ++cents;
    const sign = this.n < 0n && cents !== 0n ? "-" : "";
    return sign + cents / 100n + "." + String(cents % 100n).padStart(2, "0");
  }
}
