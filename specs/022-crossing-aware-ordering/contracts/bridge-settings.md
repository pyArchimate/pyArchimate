# Contract: bridge setting `crossing_ordering` (additive to protocol v1)

Schema delta (`specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json`, `settings.properties`):

```json
"crossing_ordering": { "type": "boolean" }
```

- Absent → default (`true`). `false` → layout identical to develop `c080dc2`.
- Non-boolean → error `INVALID_SETTING`, message `Invalid setting crossing_ordering: must be true or false`, detail `{"setting": "crossing_ordering"}`.
- Used by the `layout` operation only; `route` ignores it (route never moves nodes).
- jArchi: `pyarchimate-settings.js` gains

```js
// Auto-Layout: order nodes inside each layer so fewer connections cross (default true).
// Set to false to keep the order in which elements come from the view.
var CROSSING_ORDERING = true;
```

  validated as boolean by `lib` and sent as `settings.crossing_ordering`.
