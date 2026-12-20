import 'package:material_ui/material_ui.dart';
import 'package:image_picker/image_picker.dart';
import 'package:share_plus/share_plus.dart';

import '../api_client.dart';
import '../health_sync.dart';
import '../models.dart';
import '../widgets.dart';

class WellnessScreen extends StatefulWidget {
  final MePayload me;

  const WellnessScreen({super.key, required this.me});

  @override
  State<WellnessScreen> createState() => _WellnessScreenState();
}

class _WellnessScreenState extends State<WellnessScreen> {
  int _sectionIndex = 0; // 0: Daily, 1: Weekly & History, 2: Configured Goals (M-07)
  DateTime _selectedDate = DateTime.now();
  bool _loading = true;
  bool _syncingHealth = false;
  String? _bannerMsg;
  bool _bannerIsError = false;

  double _score = 0;
  List<WellnessGoalProgress> _dailyGoals = const [];
  List<WellnessGoalProgress> _weeklyGoals = const [];
  List<WellnessGoal> _configuredGoals = const [];
  List<Map<String, dynamic>> _entries = const [];
  List<Map<String, dynamic>> _challenges = const [];

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  String _iso(DateTime d) => d.toIso8601String().substring(0, 10);

  Future<void> _loadData() async {
    setState(() {
      _loading = true;
      _bannerMsg = null;
    });
    try {
      final dIso = _iso(_selectedDate);
      final fromIso = _iso(_selectedDate.subtract(const Duration(days: 14)));
      final results = await Future.wait([
        apiClient.request('/wellness/entries?target_date=$dIso&date_from=$fromIso&date_to=$dIso&page_size=40'),
        apiClient.request('/wellness/goals'),
        apiClient.request('/challenges'),
      ]);

      final entryRes = results[0] as Map<String, dynamic>;
      final summary = (entryRes['summary'] as Map<String, dynamic>?) ?? const {};
      final daily = (summary['daily_goals'] as List? ?? const [])
          .map((e) => WellnessGoalProgress.fromJson(e as Map<String, dynamic>))
          .toList();
      final weekly = (summary['weekly_goals'] as List? ?? const [])
          .map((e) => WellnessGoalProgress.fromJson(e as Map<String, dynamic>))
          .toList();
      final rawEntries = ((entryRes['entries'] as Map<String, dynamic>?)?['items'] as List? ?? const [])
          .cast<Map<String, dynamic>>();

      final goalsRes = (results[1] as Map<String, dynamic>)['goals'] as List? ?? const [];
      final goals = goalsRes.map((e) => WellnessGoal.fromJson(e as Map<String, dynamic>)).toList();
      final challenges = (results[2] as List).cast<Map<String, dynamic>>();

      // Reschedule local reminders dynamically from server-configured meal windows.
      await healthService.scheduleMealRemindersFromGoals(goals);

      if (!mounted) return;
      setState(() {
        _score = (summary['wellness_score'] as num?)?.toDouble() ?? 0.0;
        _dailyGoals = daily;
        _weeklyGoals = weekly;
        _entries = rawEntries;
        _configuredGoals = goals;
        _challenges = challenges;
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

  Future<void> _syncHealthConnect() async {
    setState(() {
      _syncingHealth = true;
      _bannerMsg = null;
    });
    final sync = await healthService.readTodayFromHealthConnect();
    if (!sync.available) {
      if (!mounted) return;
      setState(() {
        _syncingHealth = false;
        _bannerIsError = false;
        _bannerMsg = sync.statusMessage;
      });
      return;
    }

    final today = _iso(DateTime.now());
    int uploaded = 0;
    try {
      if ((sync.steps ?? 0) > 0) {
        await apiClient.request(
          '/wellness/entries',
          method: 'POST',
          body: {
            'metric_type': 'STEPS',
            'value': sync.steps,
            'unit': 'steps',
            'data_source': 'AUTO_HEALTH_CONNECT',
            'entry_date': today,
            'external_sync_id': 'hc_steps_${today}_${sync.steps}',
            'notes': 'Synced from Android Health Connect',
          },
        );
        uploaded++;
      }
      if ((sync.sleepHours ?? 0) > 0) {
        await apiClient.request(
          '/wellness/entries',
          method: 'POST',
          body: {
            'metric_type': 'SLEEP_HOURS',
            'value': sync.sleepHours,
            'unit': 'hours',
            'data_source': 'AUTO_HEALTH_CONNECT',
            'entry_date': today,
            'external_sync_id': 'hc_sleep_${today}_${sync.sleepHours}',
            'notes': 'Synced from Android Health Connect',
          },
        );
        uploaded++;
      }
      if (!mounted) return;
      setState(() {
        _bannerIsError = false;
        _bannerMsg = uploaded > 0 ? '${sync.statusMessage} ($uploaded uploaded)' : sync.statusMessage;
      });
      await _loadData();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bannerIsError = true;
        _bannerMsg = e.toString();
      });
    } finally {
      if (mounted) setState(() => _syncingHealth = false);
    }
  }

  Future<void> _openManualLogSheet({String? presetMetric, String? presetUnit}) async {
    String metric = presetMetric ?? 'STEPS';
    String unit = presetUnit ?? _defaultUnitForMetric(metric);
    final valCtrl = TextEditingController(text: metric.startsWith('MEAL_') ? '1' : '');
    final notesCtrl = TextEditingController();

    final submitted = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => Padding(
          padding: EdgeInsets.only(
            left: 16,
            right: 16,
            top: 16,
            bottom: MediaQuery.of(ctx).viewInsets.bottom + 16,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Manual Wellness Entry', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
              const SizedBox(height: 4),
              const Text(
                'Always available even when Health Connect or wearables are absent. Recorded as Manual Entry.',
                style: TextStyle(fontSize: 12, color: AppColors.textMuted),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: metric,
                decoration: const InputDecoration(labelText: 'Metric', border: OutlineInputBorder(), isDense: true),
                items: const [
                  DropdownMenuItem(value: 'STEPS', child: Text('Steps')),
                  DropdownMenuItem(value: 'SLEEP_HOURS', child: Text('Sleep (hours)')),
                  DropdownMenuItem(value: 'WATER_ML', child: Text('Water Intake (ml)')),
                  DropdownMenuItem(value: 'WORKOUT_KCAL', child: Text('Workout (kcal)')),
                  DropdownMenuItem(value: 'MEAL_BREAKFAST', child: Text('Breakfast Completed')),
                  DropdownMenuItem(value: 'MEAL_LUNCH', child: Text('Lunch Completed')),
                  DropdownMenuItem(value: 'MEAL_DINNER', child: Text('Dinner Completed')),
                ],
                onChanged: (v) {
                  if (v == null) return;
                  setModalState(() {
                    metric = v;
                    unit = _defaultUnitForMetric(v);
                    if (v.startsWith('MEAL_') && valCtrl.text.isEmpty) valCtrl.text = '1';
                  });
                },
              ),
              const SizedBox(height: 10),
              TextField(
                controller: valCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: 'Value ($unit)',
                  border: const OutlineInputBorder(),
                  isDense: true,
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: notesCtrl,
                decoration: const InputDecoration(labelText: 'Notes (optional)', border: OutlineInputBorder(), isDense: true),
              ),
              const SizedBox(height: 14),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                  onPressed: () async {
                    final parsed = double.tryParse(valCtrl.text.trim());
                    if (parsed == null || parsed < 0) return;
                    try {
                      await apiClient.request(
                        '/wellness/entries',
                        method: 'POST',
                        body: {
                          'metric_type': metric,
                          'value': parsed,
                          'unit': unit,
                          'data_source': 'MANUAL',
                          'entry_date': _iso(_selectedDate),
                          'notes': notesCtrl.text.trim().isEmpty ? null : notesCtrl.text.trim(),
                        },
                      );
                      if (ctx.mounted) Navigator.of(ctx).pop(true);
                    } catch (e) {
                      if (ctx.mounted) {
                        ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(e.toString())));
                      }
                    }
                  },
                  child: const Text('Save Manual Entry'),
                ),
              ),
            ],
          ),
        ),
      ),
    );

    if (submitted == true && mounted) {
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Manual entry logged and wellness score updated.';
      });
      await _loadData();
    }
  }

  String _defaultUnitForMetric(String metric) {
    switch (metric) {
      case 'STEPS':
        return 'steps';
      case 'SLEEP_HOURS':
        return 'hours';
      case 'WATER_ML':
        return 'ml';
      case 'WORKOUT_KCAL':
        return 'kcal';
      default:
        return 'meal';
    }
  }

  @override
  Widget build(BuildContext context) {
    final activeChallenge = _challenges.isNotEmpty ? _challenges.first : null;
    final dateStrip = List.generate(5, (i) => DateTime.now().subtract(Duration(days: 4 - i)));

    return Scaffold(
      appBar: AppBar(
        title: const Text('Wellness', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
        actions: [
          IconButton(
            tooltip: 'Sync Health Connect',
            onPressed: _syncingHealth ? null : _syncHealthConnect,
            icon: _syncingHealth
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.health_and_safety_outlined),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openManualLogSheet(),
        backgroundColor: AppColors.brand,
        foregroundColor: Colors.white,
        icon: const Icon(Icons.add),
        label: const Text('Log Manual'),
      ),
      body: RefreshIndicator(
        onRefresh: _loadData,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 84),
          children: [
            AppBanner(message: _bannerMsg, isError: _bannerIsError),
            // Date strip matching Reference Page 9
            SizedBox(
              height: 54,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: dateStrip.length,
                separatorBuilder: (_, __) => const SizedBox(width: 8),
                itemBuilder: (_, idx) {
                  final d = dateStrip[idx];
                  final selected = _iso(d) == _iso(_selectedDate);
                  return ChoiceChip(
                    selected: selected,
                    label: Text('${d.day}/${d.month}'),
                    onSelected: (_) {
                      setState(() => _selectedDate = d);
                      _loadData();
                    },
                  );
                },
              ),
            ),
            const SizedBox(height: 10),
            SegmentedButton<int>(
              segments: const [
                ButtonSegment(value: 0, label: Text('Daily')),
                ButtonSegment(value: 1, label: Text('Weekly & History')),
                ButtonSegment(value: 2, label: Text('Goals')),
              ],
              selected: {_sectionIndex},
              onSelectionChanged: (s) => setState(() => _sectionIndex = s.first),
            ),
            const SizedBox(height: 12),
            if (activeChallenge != null) ...[
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: AppColors.darkHeader,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('ACTIVE CHALLENGE', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: Color(0xFF94A3B8))),
                          const SizedBox(height: 2),
                          Text(
                            activeChallenge['title']?.toString() ?? 'Wellness Challenge',
                            style: const TextStyle(color: Colors.white, fontSize: 15, fontWeight: FontWeight.w700),
                          ),
                          Text(
                            '${activeChallenge['duration_days']} Days • Configurable Challenge',
                            style: const TextStyle(color: Color(0xFFCBD5E1), fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                    FilledButton(
                      style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                      onPressed: () {
                        Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (_) => ChallengeScreen(
                              me: widget.me,
                              challengeId: activeChallenge['id'].toString(),
                            ),
                          ),
                        );
                      },
                      child: const Text('Open'),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
            ],
            if (_loading)
              const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
            else if (_sectionIndex == 0) ...[
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Row(
                    children: [
                      ProgressRing(percentage: _score, size: 60),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Daily Wellness Score', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                            const SizedBox(height: 2),
                            Text(
                              '${_score.toStringAsFixed(0)}% average completion across ${_dailyGoals.length} active goals',
                              style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 12),
              if (_dailyGoals.isEmpty)
                const EmptyStateView(
                  title: 'No daily goals configured',
                  subtitle: 'HR or Company Admin can configure goals from the portal.',
                )
              else
                ..._dailyGoals.map((g) {
                  final primarySource = g.sources.isNotEmpty ? g.sources.first : 'MANUAL';
                  final hasWindow = g.windowStart != null && g.windowStart!.isNotEmpty;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Row(
                          children: [
                            ProgressRing(percentage: g.completionPct, size: 46),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Expanded(
                                        child: Text(g.title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                                      ),
                                      if (g.loggedValue > 0) SourceBadge(dataSource: primarySource),
                                    ],
                                  ),
                                  const SizedBox(height: 3),
                                  Text(
                                    '${g.loggedValue.toStringAsFixed(0)} / ${g.targetValue.toStringAsFixed(0)} ${g.unit} • ${g.scope}',
                                    style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                                  ),
                                  if (hasWindow)
                                    Text(
                                      'Reminder Window: ${g.windowStart!.substring(0, 5)} - ${(g.windowEnd ?? '').length >= 5 ? g.windowEnd!.substring(0, 5) : ''}',
                                      style: const TextStyle(fontSize: 11, color: AppColors.brand),
                                    ),
                                ],
                              ),
                            ),
                            IconButton(
                              tooltip: 'Log',
                              onPressed: () => _openManualLogSheet(presetMetric: g.metricType, presetUnit: g.unit),
                              icon: const Icon(Icons.add_circle_outline, color: AppColors.brand),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                }),
            ] else if (_sectionIndex == 1) ...[
              const Text('Weekly Goals', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              if (_weeklyGoals.isEmpty)
                const EmptyStateView(title: 'No weekly goals configured', subtitle: 'Weekly company/team goals appear here.')
              else
                ..._weeklyGoals.map(
                  (g) => Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: ListTile(
                        leading: ProgressRing(percentage: g.completionPct, size: 42),
                        title: Text(g.title, style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: Text('${g.loggedValue.toStringAsFixed(0)} / ${g.targetValue.toStringAsFixed(0)} ${g.unit}'),
                      ),
                    ),
                  ),
                ),
              const SizedBox(height: 14),
              const Text('Historical Wellness Logs (14 Days)', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              if (_entries.isEmpty)
                const EmptyStateView(title: 'No wellness entries yet', subtitle: 'Sync Health Connect or tap Log Manual.')
              else
                ..._entries.map(
                  (e) => Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: ListTile(
                        title: Text(
                          '${e['metric_type']} • ${e['value']} ${e['unit']}',
                          style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
                        ),
                        subtitle: Text(e['entry_date']?.toString() ?? ''),
                        trailing: SourceBadge(dataSource: (e['data_source'] ?? 'MANUAL').toString()),
                      ),
                    ),
                  ),
                ),
            ] else ...[
              // M-07: Active Configured Goals served from /wellness/goals
              const Text('Server-Configured Goals (Live Policy)', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 4),
              const Text(
                'Managed by HR / Company Admin via the web portal. Changes apply immediately without app updates.',
                style: TextStyle(fontSize: 12, color: AppColors.textMuted),
              ),
              const SizedBox(height: 10),
              if (_configuredGoals.isEmpty)
                const EmptyStateView(title: 'No active goals', subtitle: 'No goals found for your scope.')
              else
                ..._configuredGoals.map(
                  (g) => Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: ListTile(
                        title: Text(g.title, style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: Text(
                          '${g.targetValue.toStringAsFixed(0)} ${g.unit} • ${g.period} • Scope: ${g.scope}'
                          '${g.windowStart != null ? '\nWindow: ${g.windowStart!.substring(0, 5)} - ${g.windowEnd?.substring(0, 5) ?? ''}' : ''}',
                        ),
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

class ChallengeScreen extends StatefulWidget {
  final MePayload me;
  final String challengeId;

  const ChallengeScreen({super.key, required this.me, required this.challengeId});

  @override
  State<ChallengeScreen> createState() => _ChallengeScreenState();
}

class _ChallengeScreenState extends State<ChallengeScreen> {
  int _tab = 0; // 0: Goals, 1: Ranking, 2: Progress
  int _selectedDay = 1;
  bool _loading = true;
  bool _submitting = false;
  String? _bannerMsg;
  bool _bannerIsError = false;

  Map<String, dynamic> _challenge = const {};
  Map<String, dynamic> _myPart = const {};
  List<Map<String, dynamic>> _ranking = const [];
  List<ChallengeTask> _tasks = const [];

  final TextEditingController _numCtrl = TextEditingController();
  final TextEditingController _j1 = TextEditingController();
  final TextEditingController _j2 = TextEditingController();
  final TextEditingController _j3 = TextEditingController();
  final TextEditingController _noteCtrl = TextEditingController();
  int _photoMealCount = 1;
  String? _pickedPhotoPath;
  String? _taggedEmployeeId;

  @override
  void initState() {
    super.initState();
    _loadDetail();
  }

  @override
  void dispose() {
    _numCtrl.dispose();
    _j1.dispose();
    _j2.dispose();
    _j3.dispose();
    _noteCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadDetail() async {
    setState(() {
      _loading = true;
      _bannerMsg = null;
    });
    try {
      final res = await apiClient.request('/challenges/${widget.challengeId}') as Map<String, dynamic>;
      final tasks = (res['goals'] as List? ?? const [])
          .map((e) => ChallengeTask.fromJson(e as Map<String, dynamic>))
          .toList();
      final ranking = (res['ranking'] as List? ?? const []).cast<Map<String, dynamic>>();
      if (!mounted) return;
      setState(() {
        _challenge = (res['challenge'] as Map<String, dynamic>?) ?? const {};
        _myPart = (res['my_participation'] as Map<String, dynamic>?) ?? const {};
        _ranking = ranking;
        _tasks = tasks;
        if (tasks.isNotEmpty && !tasks.any((t) => t.dayNumber == _selectedDay)) {
          _selectedDay = tasks.first.dayNumber;
        }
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

  Future<void> _joinChallenge() async {
    setState(() {
      _submitting = true;
      _bannerMsg = null;
    });
    try {
      await apiClient.request('/challenges/${widget.challengeId}/join', method: 'POST', body: const <String, dynamic>{});
      if (!mounted) return;
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Joined challenge! Pick a day below to complete tasks.';
      });
      await _loadDetail();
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

  Future<void> _pickPhoto() async {
    final picker = ImagePicker();
    final xfile = await picker.pickImage(source: ImageSource.gallery, maxWidth: 1600);
    if (xfile != null && mounted) {
      setState(() => _pickedPhotoPath = xfile.path);
    }
  }

  Future<void> _completeTask(ChallengeTask task) async {
    setState(() {
      _submitting = true;
      _bannerMsg = null;
    });
    try {
      double? proofVal;
      String? proofText;
      String? taggedId;
      String? filePath;

      if (task.proofType == 'PHOTO') {
        proofVal = _photoMealCount.toDouble();
        filePath = _pickedPhotoPath;
      } else if (task.proofType == 'DURATION_MINUTES' || task.proofType == 'FASTING_HOURS') {
        proofVal = double.tryParse(_numCtrl.text.trim()) ?? 0;
      } else if (task.proofType == 'JOURNAL_3') {
        proofText = encodeJournal3([_j1.text, _j2.text, _j3.text]);
        proofVal = 1;
      } else if (task.proofType == 'APPRECIATION_TAG') {
        taggedId = _taggedEmployeeId;
        proofText = _noteCtrl.text.trim();
        proofVal = 1;
      } else {
        proofVal = 1;
      }

      final res = await apiClient.completeChallengeTask(
        challengeId: widget.challengeId,
        taskId: task.id,
        proofValue: proofVal,
        proofText: proofText,
        taggedEmployeeId: taggedId,
        filePath: filePath,
      );
      if (!mounted) return;
      setState(() {
        _bannerIsError = false;
        _bannerMsg = 'Day ${task.dayNumber} completed • ${res['earned_tier'] ?? 'SILVER'} Coin awarded!';
      });
      await _loadDetail();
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
    final joined = _myPart['joined'] == true;
    final pct = (_myPart['completion_pct'] as num?)?.toDouble() ?? 0.0;
    ChallengeTask? currentTask;
    for (final t in _tasks) {
      if (t.dayNumber == _selectedDay) {
        currentTask = t;
        break;
      }
    }
    final peers = _ranking.where((r) => r['employee_id'].toString() != widget.me.user.id).toList();

    return Scaffold(
      appBar: AppBar(title: Text(_challenge['title']?.toString() ?? 'Challenge', style: const TextStyle(fontSize: 17))),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _loadDetail,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  AppBanner(message: _bannerMsg, isError: _bannerIsError),
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(color: AppColors.darkHeader, borderRadius: BorderRadius.circular(10)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              '${_challenge['duration_days'] ?? 14}-Day Challenge',
                              style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w700),
                            ),
                            Text(
                              'Rank #${_myPart['rank'] ?? '-'} • ${_myPart['total_points'] ?? 0} pts',
                              style: const TextStyle(color: Color(0xFF5EEAD4), fontSize: 12, fontWeight: FontWeight.w600),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(6),
                          child: LinearProgressIndicator(
                            value: (pct / 100.0).clamp(0.0, 1.0),
                            minHeight: 8,
                            backgroundColor: const Color(0xFF1E3A42),
                            color: AppColors.brand,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text('${pct.toStringAsFixed(0)}% complete • Streak ${_myPart['current_streak'] ?? 0}d',
                                style: const TextStyle(color: Color(0xFFCBD5E1), fontSize: 12)),
                            if (!joined)
                              FilledButton(
                                onPressed: _submitting ? null : _joinChallenge,
                                style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                                child: const Text('Start Journey'),
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  SegmentedButton<int>(
                    segments: const [
                      ButtonSegment(value: 0, label: Text('Goals')),
                      ButtonSegment(value: 1, label: Text('Ranking')),
                      ButtonSegment(value: 2, label: Text('Progress')),
                    ],
                    selected: {_tab},
                    onSelectionChanged: (s) => setState(() => _tab = s.first),
                  ),
                  const SizedBox(height: 14),
                  if (_tab == 0) ...[
                    SizedBox(
                      height: 46,
                      child: ListView.separated(
                        scrollDirection: Axis.horizontal,
                        itemCount: _tasks.length,
                        separatorBuilder: (_, __) => const SizedBox(width: 6),
                        itemBuilder: (_, idx) {
                          final t = _tasks[idx];
                          final done = t.myCompletion != null;
                          final sel = t.dayNumber == _selectedDay;
                          return ChoiceChip(
                            selected: sel,
                            label: Text('Day ${t.dayNumber}${done ? ' ✓' : ''}'),
                            onSelected: (_) => setState(() => _selectedDay = t.dayNumber),
                          );
                        },
                      ),
                    ),
                    const SizedBox(height: 12),
                    if (currentTask != null) _buildTaskCard(currentTask, joined, peers),
                  ] else if (_tab == 1) ...[
                    const Text('Challenge Leaderboard', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 8),
                    if (_ranking.isEmpty)
                      const EmptyStateView(title: 'No participants yet', subtitle: 'Be the first to join this challenge.')
                    else
                      ..._ranking.map(
                        (r) => Padding(
                          padding: const EdgeInsets.only(bottom: 8),
                          child: Card(
                            child: ListTile(
                              leading: CircleAvatar(
                                backgroundColor: r['rank'] <= 3 ? AppColors.brandTint : AppColors.subtle,
                                child: Text('#${r['rank']}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                              ),
                              title: Text(r['full_name']?.toString() ?? 'Employee', style: const TextStyle(fontWeight: FontWeight.w600)),
                              subtitle: Text('Streak: ${r['current_streak']}d • ${r['completion_pct']}%'),
                              trailing: Text('${r['total_points']} pts', style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.brand)),
                            ),
                          ),
                        ),
                      ),
                  ] else ...[
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Challenge Progress Summary', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                            const SizedBox(height: 10),
                            Text('Points Earned: ${_myPart['total_points'] ?? 0}'),
                            Text('Current Streak: ${_myPart['current_streak'] ?? 0} days'),
                            Text('Completion Rate: ${pct.toStringAsFixed(1)}%'),
                            const SizedBox(height: 12),
                            Wrap(
                              spacing: 6,
                              runSpacing: 6,
                              children: _tasks.map((t) {
                                final tier = t.myCompletion?['earned_tier']?.toString();
                                return Chip(
                                  label: Text('D${t.dayNumber}: ${tier ?? 'Open'}', style: const TextStyle(fontSize: 11)),
                                  backgroundColor: tier != null ? AppColors.successBg : AppColors.subtle,
                                );
                              }).toList(),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ],
              ),
            ),
    );
  }

  Widget _buildTaskCard(ChallengeTask task, bool joined, List<Map<String, dynamic>> peers) {
    final comp = task.myCompletion;
    double? previewInput;
    if (task.proofType == 'PHOTO') {
      previewInput = _photoMealCount.toDouble();
    } else if (task.proofType == 'DURATION_MINUTES' || task.proofType == 'FASTING_HOURS') {
      previewInput = double.tryParse(_numCtrl.text.trim());
    } else {
      previewInput = 1;
    }
    final tierPreview = evaluateChallengeTierPreview(
      proofType: task.proofType,
      value: previewInput,
      rewardRules: task.rewardRules,
    );

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Text('Day ${task.dayNumber}: ${task.title}',
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                ),
                AwardCoinBadge(tier: comp?['earned_tier']?.toString() ?? (tierPreview == 'NONE' ? 'SILVER' : tierPreview)),
              ],
            ),
            const SizedBox(height: 8),
            Text(task.description, style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
            const SizedBox(height: 12),
            if (comp != null)
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(color: AppColors.successBg, borderRadius: BorderRadius.circular(8)),
                child: Text(
                  'Completed on ${comp['completion_date']} • Earned ${comp['earned_tier']} (${comp['points_awarded']} pts)',
                  style: const TextStyle(color: AppColors.successText, fontWeight: FontWeight.w600, fontSize: 13),
                ),
              )
            else ...[
              if (task.proofType == 'PHOTO') ...[
                DropdownButtonFormField<int>(
                  initialValue: _photoMealCount,
                  decoration: const InputDecoration(
                    labelText: 'Meals Uploaded (1=Silver, 2=Gold, 3=Diamond)',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  items: const [
                    DropdownMenuItem(value: 1, child: Text('1 Balanced Meal (Silver)')),
                    DropdownMenuItem(value: 2, child: Text('2 Balanced Meals (Gold)')),
                    DropdownMenuItem(value: 3, child: Text('3 Balanced Meals (Diamond)')),
                  ],
                  onChanged: (v) => setState(() => _photoMealCount = v ?? 1),
                ),
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  onPressed: _pickPhoto,
                  icon: const Icon(Icons.photo_camera_outlined, size: 18),
                  label: Text(_pickedPhotoPath == null ? 'Select Meal Photo (<= 5 MB)' : 'Photo Ready ✓'),
                ),
              ] else if (task.proofType == 'DURATION_MINUTES' || task.proofType == 'FASTING_HOURS') ...[
                TextField(
                  controller: _numCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  onChanged: (_) => setState(() {}),
                  decoration: InputDecoration(
                    labelText: task.proofType == 'FASTING_HOURS'
                        ? 'Fasting Window (hours: 12=Silver, 14=Gold, 16=Diamond)'
                        : 'Plank Duration (minutes: 1=Silver, 2=Gold, 3=Diamond)',
                    border: const OutlineInputBorder(),
                    isDense: true,
                  ),
                ),
                const SizedBox(height: 6),
                Text('Tier preview: $tierPreview', style: const TextStyle(fontSize: 12, color: AppColors.brand)),
              ] else if (task.proofType == 'JOURNAL_3') ...[
                TextField(controller: _j1, decoration: const InputDecoration(labelText: 'Gratitude #1', border: OutlineInputBorder(), isDense: true)),
                const SizedBox(height: 8),
                TextField(controller: _j2, decoration: const InputDecoration(labelText: 'Gratitude #2', border: OutlineInputBorder(), isDense: true)),
                const SizedBox(height: 8),
                TextField(controller: _j3, decoration: const InputDecoration(labelText: 'Gratitude #3', border: OutlineInputBorder(), isDense: true)),
              ] else if (task.proofType == 'APPRECIATION_TAG') ...[
                DropdownButtonFormField<String>(
                  initialValue: _taggedEmployeeId,
                  decoration: const InputDecoration(
                    labelText: 'Tag Colleague',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  items: peers
                      .map((p) => DropdownMenuItem(value: p['employee_id'].toString(), child: Text(p['full_name'].toString())))
                      .toList(),
                  onChanged: (v) => setState(() => _taggedEmployeeId = v),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _noteCtrl,
                  maxLines: 2,
                  decoration: const InputDecoration(labelText: 'Appreciation Note', border: OutlineInputBorder(), isDense: true),
                ),
              ],
              const SizedBox(height: 12),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  style: FilledButton.styleFrom(backgroundColor: AppColors.brand),
                  onPressed: (!joined || _submitting) ? null : () => _completeTask(task),
                  child: Text(!joined
                      ? 'Tap Start Journey Above First'
                      : (_submitting ? 'Submitting...' : 'Complete Day ${task.dayNumber}')),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class AwardsScreen extends StatefulWidget {
  final MePayload me;

  const AwardsScreen({super.key, required this.me});

  @override
  State<AwardsScreen> createState() => _AwardsScreenState();
}

class _AwardsScreenState extends State<AwardsScreen> {
  bool _loading = true;
  String? _error;
  int _points = 0;
  Map<String, dynamic>? _currentTier;
  Map<String, dynamic>? _nextTier;
  List<Map<String, dynamic>> _tiers = const [];
  List<Map<String, dynamic>> _grants = const [];

  @override
  void initState() {
    super.initState();
    _loadAwards();
  }

  Future<void> _loadAwards() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        apiClient.request('/awards/tiers'),
        apiClient.request('/awards/grants?page_size=50'),
      ]);
      final tiers = (results[0] as List).cast<Map<String, dynamic>>();
      final grantsRes = results[1] as Map<String, dynamic>;
      final grantsList = ((grantsRes['grants'] as Map<String, dynamic>?)?['items'] as List? ?? const [])
          .cast<Map<String, dynamic>>();
      if (!mounted) return;
      setState(() {
        _tiers = tiers;
        _points = (grantsRes['my_points'] as num?)?.toInt() ?? 0;
        _currentTier = grantsRes['current_tier'] as Map<String, dynamic>?;
        _nextTier = grantsRes['next_tier'] as Map<String, dynamic>?;
        _grants = grantsList;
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

  String _tierNameForId(String tierId) {
    for (final t in _tiers) {
      if (t['id'].toString() == tierId) return t['name'].toString();
    }
    return 'AWARD';
  }

  @override
  Widget build(BuildContext context) {
    final currentName = _currentTier?['name']?.toString() ?? 'Starter';
    final nextName = _nextTier?['name']?.toString();
    final nextMin = (_nextTier?['min_points_required'] as num?)?.toDouble() ?? 100.0;
    final progress = nextName == null ? 1.0 : (_points / nextMin).clamp(0.0, 1.0);

    return Scaffold(
      appBar: AppBar(title: const Text('Awards & Recognition', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600))),
      body: RefreshIndicator(
        onRefresh: _loadAwards,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            AppBanner(message: _error, isError: true),
            if (_loading)
              const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
            else ...[
              // Shareable Achievement Card (M-09)
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(color: AppColors.darkHeader, borderRadius: BorderRadius.circular(10)),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(widget.me.companyName, style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12)),
                        AwardCoinBadge(tier: currentName.toUpperCase()),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(widget.me.user.fullName,
                        style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 4),
                    Text('$_points Wellness Points • ${_grants.length} Awards Earned',
                        style: const TextStyle(color: Color(0xFF5EEAD4), fontSize: 13, fontWeight: FontWeight.w600)),
                    const SizedBox(height: 12),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(6),
                      child: LinearProgressIndicator(
                        value: progress,
                        minHeight: 7,
                        backgroundColor: const Color(0xFF1E3A42),
                        color: AppColors.brand,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          nextName == null
                              ? 'Top tier unlocked!'
                              : '${(nextMin - _points).clamp(0, nextMin).toInt()} pts to $nextName',
                          style: const TextStyle(color: Color(0xFFCBD5E1), fontSize: 12),
                        ),
                        TextButton.icon(
                          onPressed: () {
                            Share.share(
                              '${widget.me.user.fullName} reached $currentName tier with $_points wellness points at ${widget.me.companyName}!',
                            );
                          },
                          icon: const Icon(Icons.share, size: 16, color: Colors.white),
                          label: const Text('Share Card', style: TextStyle(color: Colors.white)),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              const Text('Award Tiers', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: _tiers
                    .map(
                      (t) => Chip(
                        avatar: const Icon(Icons.workspace_premium, size: 16),
                        label: Text('${t['name']} (${t['min_points_required']}+ pts)'),
                      ),
                    )
                    .toList(),
              ),
              const SizedBox(height: 16),
              const Text('Issued Award History', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              if (_grants.isEmpty)
                const EmptyStateView(
                  title: 'No awards granted yet',
                  subtitle: 'Complete daily wellness goals and challenges to earn Silver, Gold, or Diamond awards.',
                )
              else
                ..._grants.map((g) {
                  final tierName = _tierNameForId(g['tier_id'].toString());
                  final benefit = g['reward_benefit_snapshot']?.toString();
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Card(
                      child: ListTile(
                        leading: AwardCoinBadge(tier: tierName),
                        title: Text(g['reason']?.toString() ?? '$tierName Award',
                            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
                        subtitle: Text(
                          '${g['grant_mode']} • +${g['points_awarded']} pts • ${g['granted_at'].toString().substring(0, 10)}'
                          '${benefit != null && benefit.isNotEmpty ? '\nBenefit: $benefit' : ''}',
                          style: const TextStyle(fontSize: 12),
                        ),
                      ),
                    ),
                  );
                }),
            ],
          ],
        ),
      ),
    );
  }
}
