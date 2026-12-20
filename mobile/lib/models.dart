import 'dart:convert';
import 'dart:math';

double calculateWellnessScore(List<double> completionRatios) {
  if (completionRatios.isEmpty) return 0.0;
  final sum = completionRatios.fold<double>(0.0, (acc, r) => acc + r.clamp(0.0, 1.0));
  return double.parse(((sum / completionRatios.length) * 100.0).toStringAsFixed(1));
}

bool isAutoMeasuredSource(String dataSource) => dataSource.startsWith('AUTO');

String formatSourceLabel(String dataSource) {
  if (dataSource == 'AUTO_HEALTH_CONNECT') return 'Auto-Measured (Health Connect)';
  if (dataSource == 'AUTO_DEVICE_SENSOR') return 'Auto-Measured (Sensor)';
  return 'Manual Entry';
}

String evaluateChallengeTierPreview({
  required String proofType,
  double? value,
  Map<String, dynamic>? rewardRules,
}) {
  final rules = rewardRules ?? const <String, dynamic>{};
  final v = value ?? 0;
  if (proofType == 'PHOTO') {
    if (v <= 0) return 'NONE';
    if (v >= (rules['diamond_min'] ?? 3)) return 'DIAMOND';
    if (v >= (rules['gold_min'] ?? 2)) return 'GOLD';
    return 'SILVER';
  }
  if (proofType == 'DURATION_MINUTES' && (rules.containsKey('gold_min') || rules.containsKey('diamond_min'))) {
    if (v < (rules['silver_min'] ?? 1)) return 'NONE';
    if (v >= (rules['diamond_min'] ?? 3)) return 'DIAMOND';
    if (v >= (rules['gold_min'] ?? 2)) return 'GOLD';
    return 'SILVER';
  }
  if (proofType == 'FASTING_HOURS') {
    if (v < (rules['silver_min'] ?? 12)) return 'NONE';
    if (v >= (rules['diamond_min'] ?? 16)) return 'DIAMOND';
    if (v >= (rules['gold_min'] ?? 14)) return 'GOLD';
    return 'SILVER';
  }
  return v > 0 ? 'SILVER' : 'NONE';
}

class UserProfile {
  final String id;
  final String? companyId;
  final String email;
  final String fullName;
  final String role;
  final String? employeeCode;
  final String? departmentId;
  final String? designationId;
  final String? managerId;

  const UserProfile({
    required this.id,
    required this.companyId,
    required this.email,
    required this.fullName,
    required this.role,
    this.employeeCode,
    this.departmentId,
    this.designationId,
    this.managerId,
  });

  factory UserProfile.fromJson(Map<String, dynamic> j) => UserProfile(
        id: j['id'].toString(),
        companyId: j['company_id']?.toString(),
        email: j['email'] ?? '',
        fullName: j['full_name'] ?? '',
        role: j['role'] ?? 'EMPLOYEE',
        employeeCode: j['employee_code']?.toString(),
        departmentId: j['department_id']?.toString(),
        designationId: j['designation_id']?.toString(),
        managerId: j['manager_id']?.toString(),
      );
}

class MePayload {
  final UserProfile user;
  final String companyName;
  final String companyStatus;
  final String timezone;

  const MePayload({
    required this.user,
    required this.companyName,
    required this.companyStatus,
    required this.timezone,
  });

  factory MePayload.fromJson(Map<String, dynamic> j) => MePayload(
        user: UserProfile.fromJson(j['user'] as Map<String, dynamic>),
        companyName: j['company_name'] ?? '',
        companyStatus: j['company_status'] ?? 'ACTIVE',
        timezone: j['timezone'] ?? 'UTC',
      );
}

class AttendanceRecord {
  final String id;
  final String attendanceDate;
  final String checkInAt;
  final String? checkOutAt;
  final int? workingMinutes;
  final String status;

  const AttendanceRecord({
    required this.id,
    required this.attendanceDate,
    required this.checkInAt,
    this.checkOutAt,
    this.workingMinutes,
    required this.status,
  });

  factory AttendanceRecord.fromJson(Map<String, dynamic> j) => AttendanceRecord(
        id: j['id'].toString(),
        attendanceDate: j['attendance_date'].toString(),
        checkInAt: j['check_in_at'].toString(),
        checkOutAt: j['check_out_at']?.toString(),
        workingMinutes: j['working_minutes'] is int ? j['working_minutes'] as int : null,
        status: j['status'] ?? 'PRESENT',
      );
}

class LeaveBalance {
  final String leaveTypeId;
  final String leaveTypeName;
  final double allocatedDays;
  final double usedDays;
  final double remainingDays;

  const LeaveBalance({
    required this.leaveTypeId,
    required this.leaveTypeName,
    required this.allocatedDays,
    required this.usedDays,
    required this.remainingDays,
  });

  factory LeaveBalance.fromJson(Map<String, dynamic> j) => LeaveBalance(
        leaveTypeId: j['leave_type_id'].toString(),
        leaveTypeName: (j['leave_type_name'] ?? j['leave_type_code'] ?? 'Leave').toString(),
        allocatedDays: double.tryParse(j['allocated_days'].toString()) ?? 0,
        usedDays: double.tryParse(j['used_days'].toString()) ?? 0,
        remainingDays: double.tryParse(j['remaining_days'].toString()) ?? 0,
      );
}

class WellnessGoal {
  final String id;
  final String scope;
  final String metricType;
  final String title;
  final double targetValue;
  final String unit;
  final String period;
  final String? windowStart;
  final String? windowEnd;

  const WellnessGoal({
    required this.id,
    required this.scope,
    required this.metricType,
    required this.title,
    required this.targetValue,
    required this.unit,
    required this.period,
    this.windowStart,
    this.windowEnd,
  });

  factory WellnessGoal.fromJson(Map<String, dynamic> j) => WellnessGoal(
        id: j['id'].toString(),
        scope: j['scope'] ?? 'COMPANY',
        metricType: j['metric_type'] ?? 'STEPS',
        title: j['title'] ?? '',
        targetValue: double.tryParse(j['target_value'].toString()) ?? 0,
        unit: j['unit'] ?? '',
        period: j['period'] ?? 'DAILY',
        windowStart: j['window_start']?.toString(),
        windowEnd: j['window_end']?.toString(),
      );
}

class WellnessGoalProgress {
  final String goalId;
  final String scope;
  final String metricType;
  final String title;
  final double targetValue;
  final double loggedValue;
  final String unit;
  final double completionPct;
  final String? windowStart;
  final String? windowEnd;
  final List<String> sources;

  const WellnessGoalProgress({
    required this.goalId,
    required this.scope,
    required this.metricType,
    required this.title,
    required this.targetValue,
    required this.loggedValue,
    required this.unit,
    required this.completionPct,
    this.windowStart,
    this.windowEnd,
    this.sources = const [],
  });

  factory WellnessGoalProgress.fromJson(Map<String, dynamic> j) => WellnessGoalProgress(
        goalId: j['goal_id'].toString(),
        scope: j['scope'] ?? 'COMPANY',
        metricType: j['metric_type'] ?? '',
        title: j['title'] ?? '',
        targetValue: (j['target_value'] as num?)?.toDouble() ?? 0,
        loggedValue: (j['logged_value'] as num?)?.toDouble() ?? 0,
        unit: j['unit'] ?? '',
        completionPct: (j['completion_pct'] as num?)?.toDouble() ?? 0,
        windowStart: j['window_start']?.toString(),
        windowEnd: j['window_end']?.toString(),
        sources: (j['sources'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      );
}

class ChallengeTask {
  final String id;
  final int dayNumber;
  final String title;
  final String description;
  final String proofType;
  final Map<String, dynamic> rewardRules;
  final Map<String, dynamic>? myCompletion;

  const ChallengeTask({
    required this.id,
    required this.dayNumber,
    required this.title,
    required this.description,
    required this.proofType,
    required this.rewardRules,
    this.myCompletion,
  });

  factory ChallengeTask.fromJson(Map<String, dynamic> j) => ChallengeTask(
        id: j['id'].toString(),
        dayNumber: (j['day_number'] as num).toInt(),
        title: j['title'] ?? '',
        description: j['description'] ?? '',
        proofType: j['proof_type'] ?? 'CHECKBOX',
        rewardRules: (j['reward_rules'] as Map<String, dynamic>?) ?? const {},
        myCompletion: j['my_completion'] as Map<String, dynamic>?,
      );
}

String encodeJournal3(List<String> items) => jsonEncode(items.map((e) => e.trim()).toList());

int clampPercent(double val) => max(0, min(100, val.round()));
