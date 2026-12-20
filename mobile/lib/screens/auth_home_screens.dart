import 'package:material_ui/material_ui.dart';

import '../api_client.dart';
import '../health_sync.dart';
import '../models.dart';
import '../widgets.dart';
import 'hr_screens.dart';
import 'wellness_screens.dart';

class LoginScreen extends StatefulWidget {
  final void Function(MePayload me) onLoggedIn;

  const LoginScreen({super.key, required this.onLoggedIn});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final TextEditingController _emailCtrl = TextEditingController();
  final TextEditingController _passCtrl = TextEditingController();
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      await apiClient.login(_emailCtrl.text.trim(), _passCtrl.text);
      final meMap = await apiClient.request('/auth/me') as Map<String, dynamic>;
      final me = MePayload.fromJson(meMap);
      if (!mounted) return;
      widget.onLoggedIn(me);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _submitting = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 400),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text('Employee Wellness', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
                      const SizedBox(height: 4),
                      const Text('Sign in to your company workspace', style: TextStyle(fontSize: 13, color: AppColors.textMuted)),
                      const SizedBox(height: 16),
                      if (!apiClient.isConfigured)
                        const AppBanner(
                          isError: true,
                          message: 'API_BASE_URL is not configured in this build (--dart-define=API_BASE_URL=...).',
                        ),
                      AppBanner(message: _error, isError: true),
                      TextField(
                        controller: _emailCtrl,
                        keyboardType: TextInputType.emailAddress,
                        decoration: const InputDecoration(labelText: 'Work Email', border: OutlineInputBorder()),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _passCtrl,
                        obscureText: true,
                        decoration: const InputDecoration(labelText: 'Password', border: OutlineInputBorder()),
                      ),
                      const SizedBox(height: 16),
                      FilledButton(
                        onPressed: (_submitting || !apiClient.isConfigured) ? null : _submit,
                        style: FilledButton.styleFrom(
                          backgroundColor: AppColors.brand,
                          padding: const EdgeInsets.symmetric(vertical: 14),
                        ),
                        child: Text(_submitting ? 'Signing in...' : 'Sign In'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class MainShell extends StatefulWidget {
  final MePayload me;
  final VoidCallback onLoggedOut;

  const MainShell({super.key, required this.me, required this.onLoggedOut});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _tabIndex = 0;

  @override
  Widget build(BuildContext context) {
    final screens = [
      HomeDashboardScreen(me: widget.me, onSwitchTab: (i) => setState(() => _tabIndex = i)),
      AttendanceScreen(me: widget.me),
      LeaveScreen(me: widget.me),
      WellnessScreen(me: widget.me),
      AwardsScreen(me: widget.me),
      ProfileScreen(me: widget.me, onLoggedOut: widget.onLoggedOut),
    ];

    return Scaffold(
      body: IndexedStack(index: _tabIndex, children: screens),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (i) => setState(() => _tabIndex = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.access_time_outlined), selectedIcon: Icon(Icons.access_time_filled), label: 'Attend'),
          NavigationDestination(icon: Icon(Icons.event_note_outlined), selectedIcon: Icon(Icons.event_note), label: 'Leave'),
          NavigationDestination(icon: Icon(Icons.favorite_outline), selectedIcon: Icon(Icons.favorite), label: 'Wellness'),
          NavigationDestination(icon: Icon(Icons.emoji_events_outlined), selectedIcon: Icon(Icons.emoji_events), label: 'Awards'),
          NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Profile'),
        ],
      ),
    );
  }
}

class HomeDashboardScreen extends StatefulWidget {
  final MePayload me;
  final void Function(int tabIndex) onSwitchTab;

  const HomeDashboardScreen({super.key, required this.me, required this.onSwitchTab});

  @override
  State<HomeDashboardScreen> createState() => _HomeDashboardScreenState();
}

class _HomeDashboardScreenState extends State<HomeDashboardScreen> {
  bool _loading = true;
  String? _error;
  double _wellnessScore = 0;
  int _unreadCount = 0;
  Map<String, dynamic> _dash = const {};
  List<Map<String, dynamic>> _announcements = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final today = DateTime.now().toIso8601String().substring(0, 10);
      final results = await Future.wait([
        apiClient.request('/dashboard/summary'),
        apiClient.request('/wellness/entries?target_date=$today&page_size=5'),
        apiClient.request('/announcements'),
        apiClient.request('/notifications?page_size=20'),
      ]);
      final dash = results[0] as Map<String, dynamic>;
      final well = (results[1] as Map<String, dynamic>)['summary'] as Map<String, dynamic>? ?? const {};
      final anns = (results[2] as List).cast<Map<String, dynamic>>();
      final notifs = ((results[3] as Map<String, dynamic>)['items'] as List? ?? const []).cast<Map<String, dynamic>>();
      if (!mounted) return;
      setState(() {
        _dash = dash;
        _wellnessScore = (well['wellness_score'] as num?)?.toDouble() ?? 0.0;
        _announcements = anns;
        _unreadCount = notifs.where((n) => n['is_read'] != true).length;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = e.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(widget.me.companyName, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
            Text('Hi, ${widget.me.user.fullName}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Notifications',
            onPressed: () async {
              await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const NotificationsScreen()));
              _load();
            },
            icon: Badge(
              isLabelVisible: _unreadCount > 0,
              label: Text('$_unreadCount'),
              child: const Icon(Icons.notifications_outlined),
            ),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            AppBanner(message: _error, isError: true),
            if (_loading)
              const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
            else ...[
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Row(
                    children: [
                      ProgressRing(percentage: _wellnessScore, size: 58),
                      const SizedBox(width: 14),
                      const Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text("Today's Wellness Score", style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                            SizedBox(height: 2),
                            Text('Log water, meals, steps, or sync Health Connect.', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                          ],
                        ),
                      ),
                      FilledButton(
                        style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                        onPressed: () => widget.onSwitchTab(3),
                        child: const Text('Track'),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: Card(
                      child: InkWell(
                        onTap: () => widget.onSwitchTab(1),
                        borderRadius: BorderRadius.circular(10),
                        child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Attendance', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                              const SizedBox(height: 4),
                              Text('${_dash['present_today'] ?? 0} present today', style: const TextStyle(fontWeight: FontWeight.w700)),
                              const SizedBox(height: 2),
                              const Text('Tap to Check In/Out', style: TextStyle(fontSize: 11, color: AppColors.brand)),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Card(
                      child: InkWell(
                        onTap: () => widget.onSwitchTab(2),
                        borderRadius: BorderRadius.circular(10),
                        child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Pending Leaves', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                              const SizedBox(height: 4),
                              Text('${_dash['pending_leave_requests'] ?? 0} requests', style: const TextStyle(fontWeight: FontWeight.w700)),
                              const SizedBox(height: 2),
                              const Text('View Balances', style: TextStyle(fontSize: 11, color: AppColors.brand)),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              const Text('Announcements', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              if (_announcements.isEmpty)
                const EmptyStateView(title: 'No announcements', subtitle: 'Company updates will appear here.')
              else
                ..._announcements.map(
                  (a) => Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: ListTile(
                        title: Text(a['title']?.toString() ?? '', style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: Text(a['body']?.toString() ?? ''),
                      ),
                    ),
                  ),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

class ProfileScreen extends StatefulWidget {
  final MePayload me;
  final VoidCallback onLoggedOut;

  const ProfileScreen({super.key, required this.me, required this.onLoggedOut});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  bool _loading = true;
  List<Map<String, dynamic>> _holidays = const [];

  @override
  void initState() {
    super.initState();
    _loadHolidays();
  }

  Future<void> _loadHolidays() async {
    try {
      final list = await apiClient.request('/holidays') as List;
      if (!mounted) return;
      setState(() {
        _holidays = list.cast<Map<String, dynamic>>();
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final u = widget.me.user;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Profile & Company', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
        actions: [
          IconButton(
            tooltip: 'Settings',
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SettingsScreen(me: widget.me, onLoggedOut: widget.onLoggedOut),
                ),
              );
            },
            icon: const Icon(Icons.settings_outlined),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(u.fullName, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                  Text('${u.email} • ${u.role}', style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
                  const Divider(height: 20),
                  _InfoRow('Company', widget.me.companyName),
                  _InfoRow('Timezone', widget.me.timezone),
                  _InfoRow('Employee Code', u.employeeCode ?? 'N/A'),
                  _InfoRow('Department ID', u.departmentId ?? 'Unassigned'),
                  _InfoRow('Designation ID', u.designationId ?? 'Unassigned'),
                  _InfoRow('Manager ID', u.managerId ?? 'None'),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: ListTile(
              leading: const Icon(Icons.notifications_outlined, color: AppColors.brand),
              title: const Text('Notifications Inbox'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const NotificationsScreen())),
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.settings_outlined, color: AppColors.brand),
              title: const Text('Settings, Health Sync & Logout'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SettingsScreen(me: widget.me, onLoggedOut: widget.onLoggedOut),
                ),
              ),
            ),
          ),
          const SizedBox(height: 16),
          const Text('Holiday Calendar', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          if (_loading)
            const Center(child: CircularProgressIndicator())
          else if (_holidays.isEmpty)
            const EmptyStateView(title: 'No holidays scheduled', subtitle: 'Company holidays appear here.')
          else
            ..._holidays.map(
              (h) => Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Card(
                  child: ListTile(
                    dense: true,
                    title: Text(h['name']?.toString() ?? '', style: const TextStyle(fontWeight: FontWeight.w600)),
                    trailing: Text(h['holiday_date']?.toString() ?? '', style: const TextStyle(color: AppColors.textSecondary)),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _InfoRow extends StatelessWidget {
  final String label;
  final String value;

  const _InfoRow(this.label, this.value);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
          Flexible(
            child: Text(value, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
          ),
        ],
      ),
    );
  }
}

class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({super.key});

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  bool _loading = true;
  List<Map<String, dynamic>> _items = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final res = await apiClient.request('/notifications?page_size=30') as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _items = (res['items'] as List? ?? const []).cast<Map<String, dynamic>>();
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _markRead(String id) async {
    try {
      await apiClient.request('/notifications/$id/read', method: 'PATCH');
      await _load();
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Notifications', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600))),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _items.isEmpty
              ? const Padding(
                  padding: EdgeInsets.all(16),
                  child: EmptyStateView(title: 'All caught up', subtitle: 'No notifications yet.'),
                )
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _items.length,
                  itemBuilder: (_, idx) {
                    final n = _items[idx];
                    final unread = n['is_read'] != true;
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Card(
                        child: ListTile(
                          title: Text(n['title']?.toString() ?? '', style: const TextStyle(fontWeight: FontWeight.w600)),
                          subtitle: Text(n['body']?.toString() ?? ''),
                          trailing: unread
                              ? TextButton(onPressed: () => _markRead(n['id'].toString()), child: const Text('Read'))
                              : const Icon(Icons.done, size: 18, color: AppColors.textMuted),
                        ),
                      ),
                    );
                  },
                ),
    );
  }
}

class SettingsScreen extends StatefulWidget {
  final MePayload me;
  final VoidCallback onLoggedOut;

  const SettingsScreen({super.key, required this.me, required this.onLoggedOut});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  String? _statusMsg;

  Future<void> _rescheduleReminders() async {
    try {
      final res = await apiClient.request('/wellness/goals') as Map<String, dynamic>;
      final goals = (res['goals'] as List? ?? const []).map((e) => WellnessGoal.fromJson(e as Map<String, dynamic>)).toList();
      final count = await healthService.scheduleMealRemindersFromGoals(goals);
      if (!mounted) return;
      setState(() => _statusMsg = 'Scheduled $count local meal reminder(s) from server windows.');
    } catch (e) {
      if (!mounted) return;
      setState(() => _statusMsg = e.toString());
    }
  }

  Future<void> _logout() async {
    await apiClient.logout();
    if (!mounted) return;
    Navigator.of(context).popUntil((route) => route.isFirst);
    widget.onLoggedOut();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Settings', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600))),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_statusMsg != null) AppBanner(message: _statusMsg),
          Card(
            child: ListTile(
              title: const Text('API Endpoint'),
              subtitle: Text(apiClient.isConfigured ? apiClient.apiV1 : 'Not configured at build time'),
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.alarm, color: AppColors.brand),
              title: const Text('Refresh Local Meal Reminders'),
              subtitle: const Text('Reads breakfast/lunch/dinner windows from API'),
              onTap: _rescheduleReminders,
            ),
          ),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.logout, color: AppColors.dangerText),
              title: const Text('Secure Logout', style: TextStyle(color: AppColors.dangerText, fontWeight: FontWeight.w600)),
              onTap: _logout,
            ),
          ),
        ],
      ),
    );
  }
}
