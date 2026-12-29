# quantity-wire

This is the Rust reader for [Manufacturing Quantities](https://github.com/Echo-Scorpion/manufacturing-quantities).
From the project root, run the following with Cargo installed.

```sh
python app.py examples/11-just-over-a-pack | cargo run --quiet --locked --manifest-path rust/Cargo.toml
cargo test --locked --manifest-path rust/Cargo.toml
```

The exact requirement stays `24000000000000000001/1000000000000000000`.
The sized result preserves three whole boxes and four ordered boxes.

Use `quantity_wire::read(text)?` on a v1 result from the authority. Match on
`Decision::Sized`, `Decision::Adjusted` or `Decision::Review`. Keep every exact
value as a string. A review blocks purchase. Display strings are for people.
The command reads one compact JSON decision per line and writes its round trip
to stdout. Invalid input stops the stream with a nonzero exit.

The reader checks keys, types, bounded counts, zero consistency, known reviews,
canonical exact values (up to 512 decimal digits per component) and display
syntax. Direct Serde deserialization alone omits the validation step.
Only an authority with the original inputs can validate the commercial choice.
The crate does not calculate pack counts. A Rust calculator is conditional on
an offline purchasing requirement and independent conformance testing.

See [LICENSE](LICENSE), [NOTICE](NOTICE) and [third-party information](THIRD_PARTY.md).
