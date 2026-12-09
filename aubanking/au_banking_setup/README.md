# Banking Setup

Banking Settings provides global defaults; Banking Company Settings supplies nullable Company overrides. Settings inherit through parent_company. Boolean overrides use blank / Yes / No; blank and numeric zero inherit. Nonempty rule tables replace the inherited table. The internal settings.get helper uses aufrappe.config when installed, otherwise the same Company-to-Single resolution. Banking features require country India and enabled settings. Roles and existing ICICI custom fields are installed idempotently.
