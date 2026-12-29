//! Validate a reduced ratio without narrowing its decimal strings.
use std::cmp::Ordering;

fn digits(s: &str) -> bool {
    (1..=512).contains(&s.len())
        && s.bytes().all(|x| x.is_ascii_digit())
        && (!s.starts_with('0') || s == "0")
}

pub(super) fn exact(s: &str, signed: bool) -> bool {
    let unsigned = if signed {
        s.strip_prefix('-').unwrap_or(s)
    } else {
        s
    };
    match unsigned.split_once('/') {
        None => digits(unsigned) && s != "-0",
        Some((a, b)) => digits(a) && digits(b) && a != "0" && b != "0" && b != "1" && coprime(a, b),
    }
}

pub(super) fn display(s: &str) -> bool {
    let Some((whole, cents)) = s.strip_prefix('-').unwrap_or(s).split_once('.') else {
        return false;
    };
    digits(whole) && cents.len() == 2 && cents.bytes().all(|x| x.is_ascii_digit()) && s != "-0.00"
}

// Stein's algorithm on least-significant decimal digits first. Only the
// reduction check needs this. No operations on purchase decisions are exposed.
fn coprime(a: &str, b: &str) -> bool {
    if let (Ok(mut x), Ok(mut y)) = (a.parse::<u128>(), b.parse::<u128>()) {
        while y != 0 {
            (x, y) = (y, x % y);
        }
        return x == 1;
    }
    let magnitude = |s: &str| s.bytes().rev().map(|v| v - b'0').collect::<Vec<_>>();
    let (mut x, mut y) = (magnitude(a), magnitude(b));
    if (x[0] | y[0]) & 1 == 0 {
        return false;
    }
    loop {
        strip_twos(&mut x);
        strip_twos(&mut y);
        match x
            .len()
            .cmp(&y.len())
            .then_with(|| x.iter().rev().cmp(y.iter().rev()))
        {
            Ordering::Equal => return x == [1],
            Ordering::Less => std::mem::swap(&mut x, &mut y),
            Ordering::Greater => {}
        }
        let mut borrow = 0;
        for (i, digit) in x.iter_mut().enumerate() {
            let sub = y.get(i).copied().unwrap_or(0) + borrow;
            borrow = u8::from(*digit < sub);
            *digit = *digit + borrow * 10 - sub;
        }
        while x.last() == Some(&0) {
            x.pop();
        }
    }
}

fn strip_twos(n: &mut Vec<u8>) {
    while n[0] & 1 == 0 {
        let mut carry = 0;
        for d in n.iter_mut().rev() {
            let v = *d + carry;
            *d = v / 2;
            carry = (v % 2) * 10;
        }
        if n.last() == Some(&0) {
            n.pop();
        }
    }
}

#[test]
fn validates_beyond_machine_integers() {
    let a = "9".repeat(512);
    let b = format!("1{}", "0".repeat(511));
    assert!(exact(&format!("-{a}/{b}"), true));
    assert!(!exact(&format!("{a}/3"), false));
    assert!(!exact(&format!("{a}/{a}"), false));
    assert!(!exact(&format!("{a}1/2"), false));
}
