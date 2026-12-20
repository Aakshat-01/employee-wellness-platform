import 'package:material_ui/material_ui.dart';
import '../api_client.dart';
import '../models.dart';
import '../widgets.dart';

class AttendanceScreen extends StatefulWidget {
  final MePayload me;

  const AttendanceScreen({super.key, required this.me});

  @override
  State<AttendanceScreen> createState() => _AttendanceScreenState();
}

class _AttendanceScreenState extends State<AttendanceScreen> {
  bool _loading = true;
  bool _submitting = false;
  String? _bannerMsg;
  bool _bannerIsError = false;
  List<AttendanceRecord> _records = const [];

  @override
  void initState() {
    super.initState();
    _loadAttendance();
  }

  String _todayIso() => DateTime.now().toIso8601String().substring(0, 10);

  Future<void> _loadAttendance() async {
    setState(() {
      _loading = true;
      _bannerMsg = null;
    });
    try {
      final now = DateTime.now();
      final from = now.subtract(const Duration(days: 30)).toIso8601String().substring(0, 10);
      final to = now.toIso8601String().substring(0, 10);
      final data = await apiClient.request('/attendance?date_from=$from&date_to=$to&page_size=30');
      final items = (data['items'] as List? ?? const [])
          .map((e) => AttendanceRecord.fromJson(e as Map<String, dynamic>))
          .toList();
      if (!mounted) return;
      setState(() {
        _records = items;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    }
  }

  Future<void> _checkIn() async {
    setState(() {
      _submitting = true;
      _bannerMsg = null;
    });
    try {
      await apiClient.request('/attendance/check-in', method: 'POST', body: const <String, dynamic>{});
      if (!mounted) return;
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Checked in successfully for today.';
      });
      await _loadAttendance();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _checkOut() async {
    setState(() {
      _submitting = true;
      _bannerMsg = null;
    });
    try {
      await apiClient.request('/attendance/check-out', method: 'POST', body: const <String, dynamic>{});
      if (!mounted) return;
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Checked out successfully. Working hours recorded.';
      });
      await _loadAttendance();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  String _formatHours(int? mins) {
    if (mins == null) return 'In progress';
    final h = mins ~/ 60;
    final m = mins % 60;
    return '${h}h ${m}m';
  }

  String _formatTime(String? iso) {
    if (iso == null || iso.length < 16) return '--:--';
    return iso.substring(11, 16);
  }

  @override
  Widget build(BuildContext context) {
    final today = _todayIso();
    AttendanceRecord? todayRec;
    for (final r in _records) {
      if (r.attendanceDate == today) {
        todayRec = r;
        break;
      }
    }

    final canCheckIn = todayRec == null && !_submitting;
    final canCheckOut = todayRec != null && todayRec.checkOutAt == null && !_submitting;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Attendance', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
        actions: [
          IconButton(
            tooltip: 'Permission Requests',
            icon: const Icon(Icons.schedule_outlined),
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => PermissionsScreen(me: widget.me)),
              );
            },
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _loadAttendance,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            AppBanner(message: _bannerMsg, isError: _bannerIsError),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('TODAY', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textMuted)),
                            const SizedBox(height: 2),
                            Text(today, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: AppColors.textPrimary)),
                          ],
                        ),
                        StatusBadge(status: todayRec?.status ?? 'NOT CHECKED IN'),
                      ],
                    ),
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        Expanded(
                          child: _MetricBox(label: 'Check-In', value: _formatTime(todayRec?.checkInAt)),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: _MetricBox(label: 'Check-Out', value: _formatTime(todayRec?.checkOutAt)),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: _MetricBox(label: 'Working Hrs', value: _formatHours(todayRec?.workingMinutes)),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        Expanded(
                          child: FilledButton.icon(
                            onPressed: canCheckIn ? _checkIn : null,
                            style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                            icon: const Icon(Icons.login, size: 18),
                            label: const Text('Check In'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: OutlinedButton.icon(
                            onPressed: canCheckOut ? _checkOut : null,
                            icon: const Icon(Icons.logout, size: 18),
                            label: const Text('Check Out'),
                          ),
                        ),
                      ],
                    ),
                    if (todayRec != null && todayRec.checkOutAt != null)
                      const Padding(
                        padding: EdgeInsets.only(top: 8),
                        child: Text(
                          'Duplicate check-ins for today are blocked automatically.',
                          style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                        ),
                      ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text('Recent Attendance (30 Days)', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                TextButton(
                  onPressed: () {
                    Navigator.of(context).push(
                      MaterialPageRoute<void>(builder: (_) => PermissionsScreen(me: widget.me)),
                    );
                  },
                  child: const Text('Permissions'),
                ),
              ],
            ),
            const SizedBox(height: 6),
            if (_loading)
              const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
            else if (_records.isEmpty)
              const EmptyStateView(
                title: 'No attendance history yet',
                subtitle: 'Your daily check-in and working hour records will appear here.',
              )
            else
              ..._records.map(
                (r) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: ListTile(
                      title: Text(r.attendanceDate, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
                      subtitle: Text(
                        'In ${_formatTime(r.checkInAt)} • Out ${_formatTime(r.checkOutAt)} • ${_formatHours(r.workingMinutes)}',
                        style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                      ),
                      trailing: StatusBadge(status: r.status),
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _MetricBox extends StatelessWidget {
  final String label;
  final String value;

  const _MetricBox({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: AppColors.subtle,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 11, color: AppColors.textMuted)),
          const SizedBox(height: 2),
          Text(value, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: AppColors.textPrimary)),
        ],
      ),
    );
  }
}

class LeaveScreen extends StatefulWidget {
  final MePayload me;

  const LeaveScreen({super.key, required this.me});

  @override
  State<LeaveScreen> createState() => _LeaveScreenState();
}

class _LeaveScreenState extends State<LeaveScreen> {
  bool _loading = true;
  bool _submitting = false;
  String? _bannerMsg;
  bool _bannerIsError = false;

  List<LeaveBalance> _balances = const [];
  List<Map<String, dynamic>> _policies = const [];
  List<Map<String, dynamic>> _requests = const [];

  String? _selectedLeaveTypeId;
  DateTime _startDate = DateTime.now().add(const Duration(days: 1));
  DateTime _endDate = DateTime.now().add(const Duration(days: 1));
  final TextEditingController _reasonCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  @override
  void dispose() {
    _reasonCtrl.dispose();
    super.dispose();
  }

  String _iso(DateTime d) => d.toIso8601String().substring(0, 10);

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _bannerMsg = null;
    });
    try {
      final results = await Future.wait([
        apiClient.request('/leaves/balances'),
        apiClient.request('/leaves/policies'),
        apiClient.request('/leaves/requests?page_size=30'),
      ]);
      final balances = (results[0] as List)
          .map((e) => LeaveBalance.fromJson(e as Map<String, dynamic>))
          .toList();
      final policies = (results[1] as List).cast<Map<String, dynamic>>();
      final reqs = ((results[2] as Map<String, dynamic>)['items'] as List? ?? const [])
          .cast<Map<String, dynamic>>();
      if (!mounted) return;
      setState(() {
        _balances = balances;
        _policies = policies;
        _requests = reqs;
        _selectedLeaveTypeId ??= policies.isNotEmpty
            ? policies.first['id'].toString()
            : (balances.isNotEmpty ? balances.first.leaveTypeId : null);
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    }
  }

  Future<void> _pickDate(bool isStart) async {
    final initial = isStart ? _startDate : _endDate;
    final picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime(2024),
      lastDate: DateTime(2030),
    );
    if (picked == null || !mounted) return;
    setState(() {
      if (isStart) {
        _startDate = picked;
        if (_endDate.isBefore(_startDate)) _endDate = _startDate;
      } else {
        _endDate = picked.isBefore(_startDate) ? _startDate : picked;
      }
    });
  }

  Future<void> _applyLeave() async {
    if (_selectedLeaveTypeId == null) return;
    final reason = _reasonCtrl.text.trim();
    if (reason.length < 2) {
      setState(() {
        _bannerIsError = true;
        _bannerMsg = 'Please enter a reason (at least 2 characters).';
      });
      return;
    }
    setState(() {
      _submitting = true;
      _bannerMsg = null;
    });
    try {
      await apiClient.request(
        '/leaves/requests',
        method: 'POST',
        body: {
          'leave_type_id': _selectedLeaveTypeId,
          'start_date': _iso(_startDate),
          'end_date': _iso(_endDate),
          'reason': reason,
        },
      );
      if (!mounted) return;
      _reasonCtrl.clear();
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Leave request submitted for approval.';
      });
      await _loadAll();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _cancelRequest(String id) async {
    setState(() => _bannerMsg = null);
    try {
      await apiClient.request('/leaves/requests/$id/cancel', method: 'POST', body: const <String, dynamic>{});
      if (!mounted) return;
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Leave request cancelled.';
      });
      await _loadAll();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final typeItems = _policies.isNotEmpty
        ? _policies.map((p) => {'id': p['id'].toString(), 'name': p['name'].toString()}).toList()
        : _balances.map((b) => {'id': b.leaveTypeId, 'name': b.leaveTypeName}).toList();

    return Scaffold(
      appBar: AppBar(
        title: const Text('Leave & Time Off', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
        actions: [
          TextButton.icon(
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => PermissionsScreen(me: widget.me)),
              );
            },
            icon: const Icon(Icons.timer_outlined, size: 18),
            label: const Text('Permissions'),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _loadAll,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            AppBanner(message: _bannerMsg, isError: _bannerIsError),
            const Text('Leave Balances', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            if (_loading)
              const Padding(padding: EdgeInsets.all(16), child: Center(child: CircularProgressIndicator()))
            else if (_balances.isEmpty)
              const EmptyStateView(title: 'No leave balances', subtitle: 'Company leave quotas have not been allocated yet.')
            else
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: _balances
                    .map(
                      (b) => SizedBox(
                        width: (MediaQuery.of(context).size.width - 40) / 2,
                        child: Card(
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(b.leaveTypeName, style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
                                const SizedBox(height: 4),
                                Text(
                                  '${b.remainingDays.toStringAsFixed(1)} days',
                                  style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: AppColors.brand),
                                ),
                                Text(
                                  'Used ${b.usedDays.toStringAsFixed(1)} / ${b.allocatedDays.toStringAsFixed(1)}',
                                  style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    )
                    .toList(),
              ),
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Apply for Leave', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      key: ValueKey(_selectedLeaveTypeId),
                      initialValue: _selectedLeaveTypeId,
                      decoration: const InputDecoration(
                        labelText: 'Leave Type',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                      items: typeItems
                          .map((t) => DropdownMenuItem(value: t['id'], child: Text(t['name'] ?? 'Leave')))
                          .toList(),
                      onChanged: (v) => setState(() => _selectedLeaveTypeId = v),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton.icon(
                            onPressed: () => _pickDate(true),
                            icon: const Icon(Icons.calendar_today, size: 16),
                            label: Text('From: ${_iso(_startDate)}'),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: OutlinedButton.icon(
                            onPressed: () => _pickDate(false),
                            icon: const Icon(Icons.event, size: 16),
                            label: Text('To: ${_iso(_endDate)}'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _reasonCtrl,
                      maxLines: 2,
                      decoration: const InputDecoration(
                        labelText: 'Reason',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: _submitting ? null : _applyLeave,
                        style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                        child: Text(_submitting ? 'Submitting...' : 'Submit Leave Request'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            if (_policies.isNotEmpty) ...[
              const SizedBox(height: 16),
              const Text('Company Leave Policies', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              ..._policies.map(
                (p) => Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Card(
                    child: ListTile(
                      dense: true,
                      title: Text('${p['name']} (${p['code']})', style: const TextStyle(fontWeight: FontWeight.w600)),
                      trailing: Text('${p['annual_quota_days']} days/yr', style: const TextStyle(fontWeight: FontWeight.w600)),
                    ),
                  ),
                ),
              ),
            ],
            const SizedBox(height: 16),
            const Text('My Leave Requests', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            if (_requests.isEmpty)
              const EmptyStateView(title: 'No leave applications', subtitle: 'Submitted leave applications appear here.')
            else
              ..._requests.map((r) {
                final st = (r['status'] ?? 'PENDING').toString();
                final note = r['review_note']?.toString();
                return Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text('${r['start_date']} -> ${r['end_date']} (${r['days_count']}d)',
                                  style: const TextStyle(fontWeight: FontWeight.w600)),
                              StatusBadge(status: st),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(r['reason']?.toString() ?? '', style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
                          if (note != null && note.isNotEmpty)
                            Padding(
                              padding: const EdgeInsets.only(top: 4),
                              child: Text('Reviewer note: $note', style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
                            ),
                          if (st == 'PENDING')
                            Align(
                              alignment: Alignment.centerRight,
                              child: TextButton(
                                onPressed: () => _cancelRequest(r['id'].toString()),
                                child: const Text('Cancel Request', style: TextStyle(color: AppColors.dangerText)),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                );
              }),
          ],
        ),
      ),
    );
  }
}

class PermissionsScreen extends StatefulWidget {
  final MePayload me;

  const PermissionsScreen({super.key, required this.me});

  @override
  State<PermissionsScreen> createState() => _PermissionsScreenState();
}

class _PermissionsScreenState extends State<PermissionsScreen> {
  bool _loading = true;
  bool _submitting = false;
  String? _bannerMsg;
  bool _bannerIsError = false;

  List<Map<String, dynamic>> _requests = const [];
  String _type = 'LATE_ARRIVAL';
  DateTime _reqDate = DateTime.now();
  TimeOfDay _startTime = const TimeOfDay(hour: 9, minute: 0);
  TimeOfDay _endTime = const TimeOfDay(hour: 10, minute: 0);
  final TextEditingController _reasonCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _loadRequests();
  }

  @override
  void dispose() {
    _reasonCtrl.dispose();
    super.dispose();
  }

  String _isoDate(DateTime d) => d.toIso8601String().substring(0, 10);
  String _hhmmss(TimeOfDay t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}:00';

  Future<void> _loadRequests() async {
    setState(() {
      _loading = true;
      _bannerMsg = null;
    });
    try {
      final data = await apiClient.request('/permissions/requests?page_size=30');
      final items = (data['items'] as List? ?? const []).cast<Map<String, dynamic>>();
      if (!mounted) return;
      setState(() {
        _requests = items;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    }
  }

  Future<void> _submit() async {
    final reason = _reasonCtrl.text.trim();
    if (reason.length < 2) {
      setState(() {
        _bannerIsError = true;
        _bannerMsg = 'Please enter a reason.';
      });
      return;
    }
    setState(() {
      _submitting = true;
      _bannerMsg = null;
    });
    try {
      await apiClient.request(
        '/permissions/requests',
        method: 'POST',
        body: {
          'request_type': _type,
          'request_date': _isoDate(_reqDate),
          'start_time': _hhmmss(_startTime),
          'end_time': _hhmmss(_endTime),
          'reason': reason,
        },
      );
      if (!mounted) return;
      _reasonCtrl.clear();
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Permission request submitted.';
      });
      await _loadRequests();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Permission Requests', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
      ),
      body: RefreshIndicator(
        onRefresh: _loadRequests,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            AppBanner(message: _bannerMsg, isError: _bannerIsError),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('New Permission Request', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      initialValue: _type,
                      decoration: const InputDecoration(
                        labelText: 'Permission Type',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                      items: const [
                        DropdownMenuItem(value: 'LATE_ARRIVAL', child: Text('Late Arrival')),
                        DropdownMenuItem(value: 'EARLY_DEPARTURE', child: Text('Early Departure')),
                        DropdownMenuItem(value: 'SHORT_ABSENCE', child: Text('Short Absence')),
                      ],
                      onChanged: (v) => setState(() => _type = v ?? 'LATE_ARRIVAL'),
                    ),
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      onPressed: () async {
                        final picked = await showDatePicker(
                          context: context,
                          initialDate: _reqDate,
                          firstDate: DateTime(2024),
                          lastDate: DateTime(2030),
                        );
                        if (picked != null && mounted) setState(() => _reqDate = picked);
                      },
                      icon: const Icon(Icons.calendar_today, size: 16),
                      label: Text('Date: ${_isoDate(_reqDate)}'),
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () async {
                              final t = await showTimePicker(context: context, initialTime: _startTime);
                              if (t != null && mounted) setState(() => _startTime = t);
                            },
                            child: Text('Start: ${_hhmmss(_startTime).substring(0, 5)}'),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () async {
                              final t = await showTimePicker(context: context, initialTime: _endTime);
                              if (t != null && mounted) setState(() => _endTime = t);
                            },
                            child: Text('End: ${_hhmmss(_endTime).substring(0, 5)}'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _reasonCtrl,
                      maxLines: 2,
                      decoration: const InputDecoration(
                        labelText: 'Reason',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                    const SizedBox(height: 12),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: _submitting ? null : _submit,
                        style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                        child: Text(_submitting ? 'Submitting...' : 'Submit Permission Request'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            const Text('Approval History', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            if (_loading)
              const Padding(padding: EdgeInsets.all(20), child: Center(child: CircularProgressIndicator()))
            else if (_requests.isEmpty)
              const EmptyStateView(title: 'No permission requests', subtitle: 'Your late arrival or short absence requests appear here.')
            else
              ..._requests.map((r) {
                final note = r['review_note']?.toString();
                return Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text('${r['request_type']} • ${r['request_date']}', style: const TextStyle(fontWeight: FontWeight.w600)),
                              StatusBadge(status: (r['status'] ?? 'PENDING').toString()),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(
                            '${r['start_time'].toString().substring(0, 5)} - ${r['end_time'].toString().substring(0, 5)} (${r['duration_minutes']} min)',
                            style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
                          ),
                          const SizedBox(height: 4),
                          Text(r['reason']?.toString() ?? '', style: const TextStyle(fontSize: 13)),
                          if (note != null && note.isNotEmpty)
                            Padding(
                              padding: const EdgeInsets.only(top: 4),
                              child: Text('Reviewer note: $note', style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
                            ),
                        ],
                      ),
                    ),
                  ),
                );
              }),
          ],
        ),
      ),
    );
  }
}
