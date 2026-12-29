use quantity_wire::read;

#[test]
fn packet_answers_survive_roundtrip() {
    let mut count = 0;
    for path in std::fs::read_dir("../expected").unwrap() {
        let path = path.unwrap().path();
        if path.extension().and_then(|p| p.to_str()) != Some("json") {
            continue;
        }
        let text = std::fs::read_to_string(path).unwrap();
        let packet = read(&text).unwrap();
        assert_eq!(
            serde_json::to_value(&packet).unwrap(),
            serde_json::from_str::<serde_json::Value>(&text).unwrap()
        );
        count += 1;
    }
    assert!(count >= 30);
}

#[test]
fn rejects_wrong_types_and_unsafe_counts() {
    let text = include_str!("../../expected/11-just-over-a-pack.json");
    for bad in [
        text.replace("\"48\"", "48"),
        text.replace("\"48\"", "\"048\""),
        text.replace("\"48\"", "\"96/2\""),
        text.replace("\"48\"", "\"-1\""),
        text.replace("\"48\"", "\"1/0\""),
        text.replace("\"48\"", "\"49/1\""),
        text.replace("\"order_packs\": 4", "\"order_packs\": 9007199254740992"),
        text.replace("\"order_packs\": 4", "\"order_packs\": 1"),
    ] {
        assert_ne!(bad, text);
        assert!(read(&bad).is_err(), "{bad}");
    }
    for input in [
        r#"{"status":"review","code":"unknown"}"#,
        r#"{"status":"review","code":"missing_terms","received":"0"}"#,
        r#"{"status":"adjusted","exact":"-1/1000","display":"-0.00"}"#,
        r#"{"status":"adjusted","exact":"1","display":"1"}"#,
        r#"{"status":"adjusted","exact":"1","exact":"2","display":"1.00"}"#,
    ] {
        assert!(read(input).is_err());
    }
}
