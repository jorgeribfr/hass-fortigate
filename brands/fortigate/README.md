# FortiGate brand assets

Official Fortinet brand icons for the Home Assistant **FortiGate** custom integration.

Source copies for `custom_components/fortigate/brand/` (required since Home Assistant 2026.3). The UI loads them from the local brands API (`/api/brands/integration/fortigate/...`), not from the integration folder root.

These match the assets used for the core [FortiOS integration](https://www.home-assistant.io/integrations/fortios/) on the [Home Assistant brands](https://github.com/home-assistant/brands) repository.

## Files

- `icon.png` — 256×256 integration icon (`icon@2x.png` is 512×512)
- `logo.png` — expanded logo
- `dark_icon.png` — dark-theme icon variant (`dark_icon@2x.png` is 512×512)

After editing assets here, copy them into `custom_components/fortigate/brand/` and regenerate the `@2x` variants.

## Optional: Home Assistant Brands CDN

You can still open a PR to [home-assistant/brands](https://github.com/home-assistant/brands) under `custom_integrations/fortigate/` for users on older setups. Local `brand/` images take precedence on 2026.3+.