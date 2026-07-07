frappe.pages['marketplace'].on_page_load = function (wrapper) {
	frappe.marketplace = new MarketplacePage(wrapper);
}

class MarketplacePage {
	constructor(wrapper) {
		this.wrapper = wrapper;
		this.page = frappe.ui.make_app_page({
			parent: wrapper,
			title: 'App Marketplace',
			single_column: true
		});
		this.current_category = 'All';
		this.search_term = '';
		this.all_apps = [];

		this.make_toolbar();
		this.make_body();
		this.load_apps();
	}

	make_toolbar() {
		// Search box
		this.search_input = $(`
            <input type="text"
                class="form-control"
                placeholder="Search 236+ Frappe apps..."
                style="max-width:320px; display:inline-block; margin-right:8px;">
        `).appendTo(this.page.set_secondary_action(''));

		this.page.clear_secondary_action();

		$(this.page.body).before(`
            <div style="padding: 12px 16px; border-bottom: 1px solid var(--border-color);
                        display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
                <input type="text" id="mp-search"
                    class="form-control"
                    placeholder="🔍  Search 236+ apps..."
                    style="max-width:280px;">
                <select id="mp-category" class="form-control" style="max-width:160px;">
                    <option value="All">All Categories</option>
                    <option value="HR">HR</option>
                    <option value="Finance">Finance</option>
                    <option value="POS">POS</option>
                    <option value="Healthcare">Healthcare</option>
                    <option value="Education">Education</option>
                    <option value="Integration">Integration</option>
                    <option value="Utility">Utility</option>
                    <option value="Other">Other</option>
                </select>
                <label style="font-size:13px; color:var(--text-muted); cursor:pointer;">
                    <input type="checkbox" id="mp-installed"> Installed only
                </label>
                <button class="btn btn-xs btn-default" id="mp-refresh"
                    style="margin-left:auto;">
                    🔄 Refresh Catalog
                </button>
            </div>
        `);

		// Events
		$('#mp-search').on('input', frappe.utils.debounce(() => {
			this.search_term = $('#mp-search').val();
			this.render_apps();
		}, 300));

		$('#mp-category').on('change', () => {
			this.current_category = $('#mp-category').val();
			this.render_apps();
		});

		$('#mp-installed').on('change', () => {
			this.render_apps();
		});

		$('#mp-refresh').on('click', () => this.refresh_catalog());
	}

	make_body() {
		this.stats_bar = $(`
            <div id="mp-stats"
                style="padding:10px 16px; font-size:13px; color:var(--text-muted);">
                Loading...
            </div>
        `).appendTo(this.page.body);

		this.grid = $(`
            <div id="mp-grid" style="
                display: grid;
                grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
                gap: 14px;
                padding: 16px;
            "></div>
        `).appendTo(this.page.body);
	}

	load_apps() {
		$('#mp-grid').html(`
            <div style="grid-column:1/-1; text-align:center;
                        padding:60px; color:var(--text-muted);">
                Loading apps...
            </div>
        `);

		frappe.call({
			method: 'marketplace.api.github.get_app_list',
			args: { search: '', category: 'All', installed_only: 0 },
			callback: (r) => {
				if (r.message) {
					this.all_apps = r.message;
					this.render_apps();
				}
			}
		});
	}

	render_apps() {
		const search = this.search_term.toLowerCase();
		const category = this.current_category;
		const installed_only = $('#mp-installed').is(':checked');

		let apps = this.all_apps.filter(app => {
			const match_search =
				!search ||
				(app.app_name || '').toLowerCase().includes(search) ||
				(app.description || '').toLowerCase().includes(search);

			const match_cat =
				category === 'All' || app.category === category;

			const match_installed =
				!installed_only || app.is_installed;

			return match_search && match_cat && match_installed;
		});

		// Sort: installed first, then by stars
		apps.sort((a, b) => {
			if (b.is_installed !== a.is_installed)
				return b.is_installed - a.is_installed;
			return (b.stars || 0) - (a.stars || 0);
		});

		$('#mp-stats').html(`
            Showing <b>${apps.length}</b> of <b>${this.all_apps.length}</b> apps
            ${installed_only ? '· <b>' + apps.length + '</b> installed' : ''}
        `);

		if (!apps.length) {
			$('#mp-grid').html(`
                <div style="grid-column:1/-1; text-align:center;
                            padding:60px; color:var(--text-muted);">
                    No apps found for "<b>${search}</b>"
                </div>
            `);
			return;
		}

		$('#mp-grid').html(apps.map(app => this.app_card_html(app)).join(''));

		// Bind install buttons
		$('#mp-grid').find('.mp-install-btn').on('click', (e) => {
			const btn = $(e.currentTarget);
			const app_name = btn.data('app');
			const github_url = btn.data('url');
			this.install_app(app_name, github_url, btn);
		});
	}

	app_card_html(app) {
		const stars = app.stars ? `⭐ ${app.stars.toLocaleString()}` : '';
		const archived = app.is_archived
			? `<span style="background:#FAECE7;color:#712B13;font-size:10px;
                            padding:2px 7px;border-radius:20px;font-weight:500;">
                Archived</span>`
			: '';
		const installed_badge = app.is_installed
			? `<span style="background:#E1F5EE;color:#085041;font-size:10px;
                            padding:2px 7px;border-radius:20px;font-weight:500;">
                ✓ Installed</span>`
			: '';
		const category_badge = `
            <span style="background:#EEEDFE;color:#3C3489;font-size:10px;
                         padding:2px 7px;border-radius:20px;font-weight:500;">
                ${app.category || 'Utility'}</span>`;

		const action_btn = app.is_installed
			? `<button class="btn btn-xs btn-default" disabled
                style="opacity:0.5;cursor:not-allowed;">
                ✓ Installed</button>`
			: app.is_archived
				? `<button class="btn btn-xs btn-default" disabled
                style="opacity:0.5;cursor:not-allowed;">
                Archived</button>`
				: `<button class="btn btn-xs btn-primary mp-install-btn"
                data-app="${app.app_name}"
                data-url="${app.github_url}">
                Install</button>`;

		return `
            <div style="
                background: var(--card-bg);
                border: 1px solid var(--border-color);
                border-radius: 10px;
                padding: 16px;
                display: flex;
                flex-direction: column;
                gap: 8px;
                transition: box-shadow 0.2s;
            "
            onmouseover="this.style.boxShadow='0 4px 12px rgba(0,0,0,0.08)'"
            onmouseout="this.style.boxShadow='none'">

                <div style="display:flex; justify-content:space-between; align-items:flex-start;">
                    <div style="font-size:15px; font-weight:500;
                                color:var(--text-color); flex:1;">
                        ${app.app_name}
                    </div>
                    <div style="display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end;">
                        ${installed_badge}
                        ${archived}
                    </div>
                </div>

                <div style="font-size:12px; color:var(--text-muted);
                            line-height:1.5; flex:1; min-height:40px;">
                    ${(app.description || '').slice(0, 120)}${app.description && app.description.length > 120 ? '...' : ''}
                </div>

                <div style="display:flex; justify-content:space-between;
                            align-items:center; margin-top:4px;">
                    <div style="display:flex; gap:6px; align-items:center;">
                        ${category_badge}
                        <span style="font-size:11px; color:var(--text-muted);">
                            ${stars}
                        </span>
                    </div>
                    <div style="display:flex; gap:6px;">
                        <a href="${app.github_url}" target="_blank"
                            class="btn btn-xs btn-default">
                            GitHub ↗
                        </a>
                        ${action_btn}
                    </div>
                </div>
            </div>
        `;
	}

	install_app(app_name, github_url, btn) {
		// For self-hosted: show commands to copy instead of auto-running
		const site_name = frappe.boot.sitename || window.location.hostname;

		const dialog = new frappe.ui.Dialog({
			title: `Install ${app_name}`,
			fields: [
				{
					fieldtype: 'HTML',
					fieldname: 'instructions',
					options: `
						<div style="padding: 8px 0;">
							<p style="font-size:13px;color:var(--text-muted);margin-bottom:16px;">
								Run these commands in your bench directory:
							</p>

							<div style="margin-bottom:12px;">
								<div style="font-size:11px;font-weight:500;
									color:var(--text-muted);margin-bottom:4px;">
									STEP 1 — Get the app
								</div>
								<div style="display:flex;gap:8px;align-items:center;">
									<code id="cmd1" style="flex:1;background:var(--fg-color);
										border:1px solid var(--border-color);
										border-radius:6px;padding:10px 12px;
										font-size:13px;display:block;word-break:break-all;">
										bench get-app ${github_url}
									</code>
									<button class="btn btn-xs btn-default"
										onclick="
											navigator.clipboard.writeText('bench get-app ${github_url}');
											this.textContent='Copied!';
											setTimeout(()=>this.textContent='Copy',1500);
										">Copy</button>
								</div>
							</div>

							<div style="margin-bottom:12px;">
								<div style="font-size:11px;font-weight:500;
									color:var(--text-muted);margin-bottom:4px;">
									STEP 2 — Install on your site
								</div>
								<div style="display:flex;gap:8px;align-items:center;">
									<code style="flex:1;background:var(--fg-color);
										border:1px solid var(--border-color);
										border-radius:6px;padding:10px 12px;
										font-size:13px;display:block;word-break:break-all;">
										bench --site ${site_name} install-app ${app_name.toLowerCase().replace(/ /g,'_')}
									</code>
									<button class="btn btn-xs btn-default"
										onclick="
											navigator.clipboard.writeText('bench --site ${site_name} install-app ${app_name.toLowerCase().replace(/ /g,'_')}');
											this.textContent='Copied!';
											setTimeout(()=>this.textContent='Copy',1500);
										">Copy</button>
								</div>
							</div>

							<div style="margin-bottom:12px;">
								<div style="font-size:11px;font-weight:500;
									color:var(--text-muted);margin-bottom:4px;">
									STEP 3 — Run migration
								</div>
								<div style="display:flex;gap:8px;align-items:center;">
									<code style="flex:1;background:var(--fg-color);
										border:1px solid var(--border-color);
										border-radius:6px;padding:10px 12px;
										font-size:13px;display:block;word-break:break-all;">
										bench --site ${site_name} migrate
									</code>
									<button class="btn btn-xs btn-default"
										onclick="
											navigator.clipboard.writeText('bench --site ${site_name} migrate');
											this.textContent='Copied!';
											setTimeout(()=>this.textContent='Copy',1500);
										">Copy</button>
								</div>
							</div>

							<div style="margin-bottom:12px;">
								<div style="font-size:11px;font-weight:500;
									color:var(--text-muted);margin-bottom:4px;">
									STEP 4 — Restart bench
								</div>
								<div style="display:flex;gap:8px;align-items:center;">
									<code style="flex:1;background:var(--fg-color);
										border:1px solid var(--border-color);
										border-radius:6px;padding:10px 12px;
										font-size:13px;display:block;">
										bench restart
									</code>
									<button class="btn btn-xs btn-default"
										onclick="
											navigator.clipboard.writeText('bench restart');
											this.textContent='Copied!';
											setTimeout(()=>this.textContent='Copy',1500);
										">Copy</button>
								</div>
							</div>

							<div style="background:#E1F5EE;border-left:3px solid #1D9E75;
								padding:10px 14px;border-radius:0 6px 6px 0;
								font-size:12px;color:#085041;margin-top:8px;">
								💡 Run all commands from your <b>frappe-bench</b> directory
							</div>
						</div>
					`
				}
			],
			primary_action_label: 'Done',
			primary_action: () => dialog.hide()
		});
		dialog.show();
	}

	poll_install_status(log_name, app_name, btn) {
		const dialog = new frappe.ui.Dialog({
			title: `Installing ${app_name}...`,
			fields: [{
				fieldtype: 'Code',
				fieldname: 'output',
				label: 'Install Output',
				read_only: 1,
				options: 'Text',
			}],
		});
		dialog.show();

		const interval = setInterval(() => {
			frappe.call({
				method: 'marketplace.api.installer.get_install_status',
				args: { log_name },
				callback: (r) => {
					if (!r.message) return;

					const { status, output, error } = r.message;
					dialog.set_value('output', output || 'Running...');

					if (status === 'Success') {
						clearInterval(interval);
						dialog.set_title(`✅ ${app_name} installed!`);
						btn.text('✓ Installed').prop('disabled', true)
							.css('background', '#E1F5EE')
							.css('color', '#085041');
						frappe.show_alert({
							message: `${app_name} installed successfully!`,
							indicator: 'green'
						});
						this.load_apps(); // refresh grid
					} else if (status === 'Failed') {
						clearInterval(interval);
						dialog.set_title(`❌ Install failed`);
						dialog.set_value('output',
							(output || '') + '\n\nERROR:\n' + (error || ''));
						btn.text('Install').prop('disabled', false);
						frappe.show_alert({
							message: `${app_name} install failed. Check the log.`,
							indicator: 'red'
						});
					}
				}
			});
		}, 3000); // poll every 3 seconds
	}

	refresh_catalog() {
		const btn = $('#mp-refresh');
		btn.text('Refreshing...').prop('disabled', true);

		frappe.call({
			method: 'marketplace.api.github.refresh_app_catalog',
			callback: (r) => {
				btn.text('🔄 Refresh Catalog').prop('disabled', false);
				if (r.message && r.message.success) {
					frappe.show_alert({
						message: `Catalog refreshed — ${r.message.updated} apps updated`,
						indicator: 'green'
					});
					this.load_apps();
				}
			}
		});
	}
}