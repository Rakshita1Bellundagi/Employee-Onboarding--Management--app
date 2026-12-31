frappe.pages["eo-settings"].on_page_load = async function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Onboarding Settings", single_column: true });
	page.main.addClass("eo-shell");
	const $nav = $('<div class="eo-nav-mount"></div>').appendTo(page.main);
	const $root = $('<main class="eo-container" aria-label="Onboarding Settings"></main>').appendTo(page.main);

	async function render() {
		const [boot, s] = await Promise.all([EO.loadBootstrap(true), EO.api("onboarding.get_admin_settings")]);
		$nav.html(EO.renderNav("eo-settings", boot));
		const tpls = (boot.masters && boot.masters.hrms_templates) || [];
		const tplOpts = `<option value="">— None (Optional) —</option>` + tpls.map((t) => `<option value="${EO.esc(t)}" ${s.default_hrms_onboarding_template === t ? "selected" : ""}>${EO.esc(t)}</option>`).join("");

		$root.html(`
			<div class="eo-header"><div><h1 class="eo-title">Settings</h1><p class="eo-subtitle">Google Drive storage mode (MY_DRIVE / SHARED_DRIVE), OAuth health, FY policy, upload rules, and declarations.</p></div>
			<div class="eo-actions"><button type="button" class="eo-btn" id="st-cache">Clear Redis Cache</button><button type="button" class="eo-btn" id="st-test">Test Drive Connection</button><button type="button" class="eo-btn eo-btn-primary" id="st-save">Save Settings</button></div></div>

			<div class="eo-card">
				<div class="eo-card-title"><span>Google Drive API v3 & Health</span>${EO.badge(s.drive_configured ? "Connected" : "Inactive")}</div>
				<div class="eo-alert ${s.last_connection_error ? "eo-alert-danger" : "eo-alert-info"}">
					<strong>Last Check:</strong> ${EO.esc(s.last_connection_status)} ${s.last_connection_checked_on ? `(${EO.esc(s.last_connection_checked_on)})` : ""}
					${s.last_connection_error ? `<div style="margin-top:4px;">${EO.esc(s.last_connection_error)}</div>` : ""}
				</div>
				<div class="eo-form-grid-2">
					<div class="eo-field eo-span-full"><label class="eo-checkbox-row"><input type="checkbox" id="s-en" ${s.drive_enabled ? "checked" : ""}/><span>Enable Google Drive Document Storage</span></label></div>
					<div class="eo-field"><label>Storage Mode</label><select id="s-mode"><option value="MY_DRIVE" ${s.storage_mode === "MY_DRIVE" ? "selected" : ""}>MY_DRIVE (Personal Gmail / Pilot)</option><option value="SHARED_DRIVE" ${s.storage_mode === "SHARED_DRIVE" ? "selected" : ""}>SHARED_DRIVE (Company Workspace Production)</option></select></div>
					<div class="eo-field"><label>Auth Mode</label><select id="s-auth"><option value="OAuth 2.0" ${s.auth_mode === "OAuth 2.0" ? "selected" : ""}>OAuth 2.0</option><option value="Service Account" ${s.auth_mode === "Service Account" ? "selected" : ""}>Service Account</option></select></div>
					<div class="eo-field"><label>Root Folder Name</label><input type="text" id="s-rname" value="${EO.esc(s.root_folder_name)}"/></div>
					<div class="eo-field"><label>Root Folder ID</label><input type="text" id="s-rid" value="${EO.esc(s.root_folder_id)}"/></div>
					<div class="eo-field"><label>Shared Drive ID (SHARED_DRIVE only)</label><input type="text" id="s-sdid" value="${EO.esc(s.shared_drive_id)}"/></div>
					<div class="eo-field"><label>OAuth Client ID</label><input type="text" id="s-cid" value="${EO.esc(s.oauth_client_id)}"/></div>
					<div class="eo-field"><label>OAuth Client Secret ${s.has_oauth_secret ? `<span style="color:#065f46;">(Saved)</span>` : ""}</label><input type="password" id="s-csec" placeholder="Leave blank to keep"/></div>
					<div class="eo-field"><label>OAuth Refresh Token ${s.has_oauth_refresh ? `<span style="color:#065f46;">(Saved)</span>` : ""}</label><input type="password" id="s-rtok" placeholder="Leave blank to keep"/></div>
					<div class="eo-field eo-span-full"><label>Service Account JSON (Service Account mode) ${s.has_sa_json ? `<span style="color:#065f46;">(Saved)</span>` : ""}</label><textarea id="s-sa" placeholder="Leave blank to keep"></textarea></div>
				</div>
			</div>

			<div class="eo-card">
				<div class="eo-card-title">FY Policy, Validation, Automation & HRMS Reuse</div>
				<div class="eo-form-grid-2">
					<div class="eo-field eo-span-full"><label class="eo-checkbox-row"><input type="checkbox" id="s-auto" ${s.auto_allocate_id_on_save ? "checked" : ""}/><span>Auto-allocate Employee ID & create Drive folders on Step 1 Save</span></label></div>
					<div class="eo-field"><label>Financial Year Start Month (4 = April)</label><input type="number" id="s-fy" min="1" max="12" value="${s.financial_year_start_month}"/></div>
					<div class="eo-field"><label>Max File Size (MB)</label><input type="number" id="s-max" min="1" max="50" value="${s.max_file_size_mb}"/></div>
					<div class="eo-field"><label>Experience Doc Threshold (Years)</label><input type="number" step="0.5" min="0" id="s-expth" value="${s.experience_doc_threshold_years ?? 1}"/></div>
					<div class="eo-field"><label>Allowed Extensions</label><input type="text" id="s-ext" value="${EO.esc(s.allowed_extensions)}"/></div>
					<div class="eo-field"><label>Default HRMS Onboarding Template</label><select id="s-tpl">${tplOpts}</select></div>
					<div class="eo-field"><label class="eo-checkbox-row"><input type="checkbox" id="s-inapp" ${s.enable_in_app_notifications ? "checked" : ""}/><span>In-app notifications</span></label></div>
					<div class="eo-field"><label class="eo-checkbox-row"><input type="checkbox" id="s-email" ${s.enable_email_notifications ? "checked" : ""}/><span>Email notifications (SMTP)</span></label></div>
				</div>
			</div>

			<div class="eo-card">
				<div class="eo-card-title"><span>Company Introduction Video (YouTube)</span>${s.intro_video_youtube_id ? EO.badge("Connected") : EO.badge("Inactive")}</div>
				<div class="eo-form-grid-2">
					<div class="eo-field eo-span-full">
						<label>YouTube Video URL (shown after Step 7 Documents before Declarations)</label>
						<input type="text" id="s-yt-url" value="${EO.esc(s.intro_video_youtube_url || "")}" placeholder="https://youtu.be/meTpzQStuYI"/>
						<div style="font-size:12px;color:#3f3f46;margin-top:5px;">
							${s.intro_video_youtube_id
								? `Active Video ID: <strong class="eo-mono">${EO.esc(s.intro_video_youtube_id)}</strong> · <a class="eo-link" target="_blank" rel="noopener" href="https://youtu.be/${encodeURIComponent(s.intro_video_youtube_id)}">Open on YouTube</a>`
								: `Leave blank to use the built-in corporate MP4 video.`}
						</div>
					</div>
				</div>
			</div>

			<div class="eo-card">
				<div class="eo-card-title">Declarations & Consent (EN / HI / KN)</div>
				<div class="eo-form-grid-2">
					<div class="eo-field"><label>Declaration Version</label><input type="text" id="s-ver" value="${EO.esc(s.declaration_version)}"/></div>
					<div class="eo-field"><label class="eo-checkbox-row"><input type="checkbox" id="s-score" ${s.enable_score ? "checked" : ""}/><span>Enable applicable options score</span></label></div>
					<div class="eo-field eo-span-full"><label>English Declaration</label><textarea id="s-en">${EO.esc(s.declaration_text_en)}</textarea></div>
					<div class="eo-field eo-span-full"><label>Hindi Declaration (हिन्दी)</label><textarea id="s-hi">${EO.esc(s.declaration_text_hi)}</textarea></div>
					<div class="eo-field eo-span-full"><label>Kannada Declaration (ಕನ್ನಡ)</label><textarea id="s-kn">${EO.esc(s.declaration_text_kn)}</textarea></div>
					<div class="eo-field eo-span-full"><label>Additional Disclaimer</label><textarea id="s-add">${EO.esc(s.additional_disclaimer_text)}</textarea></div>
				</div>
			</div>
		`);
		$root.find("#st-save").on("click", async () => {
			await EO.api("onboarding.save_admin_settings", { payload: JSON.stringify({
				drive_enabled: $root.find("#s-en").is(":checked") ? 1 : 0,
				storage_mode: $root.find("#s-mode").val(), auth_mode: $root.find("#s-auth").val(),
				root_folder_name: $root.find("#s-rname").val(), root_folder_id: $root.find("#s-rid").val(),
				shared_drive_id: $root.find("#s-sdid").val(), oauth_client_id: $root.find("#s-cid").val(),
				oauth_client_secret: $root.find("#s-csec").val(), oauth_refresh_token: $root.find("#s-rtok").val(),
				service_account_json: $root.find("#s-sa").val(),
				financial_year_start_month: parseInt($root.find("#s-fy").val(), 10) || 4,
				max_file_size_mb: parseInt($root.find("#s-max").val(), 10) || 10,
				experience_doc_threshold_years: parseFloat($root.find("#s-expth").val()) || 0,
				allowed_extensions: $root.find("#s-ext").val(),
				auto_allocate_id_on_save: $root.find("#s-auto").is(":checked") ? 1 : 0,
				intro_video_youtube_url: $root.find("#s-yt-url").val(),
				default_hrms_onboarding_template: $root.find("#s-tpl").val(),
				enable_in_app_notifications: $root.find("#s-inapp").is(":checked") ? 1 : 0,
				enable_email_notifications: $root.find("#s-email").is(":checked") ? 1 : 0,
				declaration_version: $root.find("#s-ver").val(),
				enable_score: $root.find("#s-score").is(":checked") ? 1 : 0,
				declaration_text_en: $root.find("#s-en").val(), declaration_text_hi: $root.find("#s-hi").val(),
				declaration_text_kn: $root.find("#s-kn").val(), additional_disclaimer_text: $root.find("#s-add").val(),
			}) }, { freeze: true });
			frappe.show_alert({ message: __("Settings saved."), indicator: "green" });
			render();
		});
		$root.find("#st-cache").on("click", async () => { await EO.api("onboarding.clear_onboarding_cache", {}, { freeze: true }); EO._bootstrap = null; frappe.show_alert({ message: __("Redis cache cleared."), indicator: "green" }); });
		$root.find("#st-test").on("click", async () => {
			try {
				const r = await EO.api("documents.test_drive_connection", {}, { freeze: true, freeze_message: "Testing Google Drive..." });
				frappe.msgprint({ title: __("Drive Connected"), indicator: "green", message: __("Connected [{0}] to <strong>{1}</strong> ({2}).", [EO.esc(r.storage_mode), EO.esc(r.folder_name), EO.esc(r.folder_id)]) });
			} finally { render(); }
		});
	}
	wrapper._eoRender = render;
	await render();
};
frappe.pages["eo-settings"].on_page_show = (w) => { if (w._eoRender) w._eoRender(); };
