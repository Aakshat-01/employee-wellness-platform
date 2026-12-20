import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:health/health.dart';
import 'package:timezone/data/latest.dart' as tz_data;
import 'package:timezone/timezone.dart' as tz;

import 'models.dart';

class HealthSyncResult {
  final bool available;
  final String statusMessage;
  final int? steps;
  final double? sleepHours;

  const HealthSyncResult({
    required this.available,
    required this.statusMessage,
    this.steps,
    this.sleepHours,
  });
}

class HealthAndRemindersService {
  final FlutterLocalNotificationsPlugin _notifications = FlutterLocalNotificationsPlugin();
  bool _notificationsInitialized = false;

  Future<void> initNotifications() async {
    if (_notificationsInitialized) return;
    tz_data.initializeTimeZones();
    const androidInit = AndroidInitializationSettings('@mipmap/ic_launcher');
    const settings = InitializationSettings(android: androidInit);
    await _notifications.initialize(settings);
    _notificationsInitialized = true;
  }

  /// Schedule local meal reminders dynamically from server-configured WellnessGoal windows.
  Future<int> scheduleMealRemindersFromGoals(List<WellnessGoal> goals) async {
    await initNotifications();
    await _notifications.cancelAll();
    int scheduled = 0;

    final mealGoals = goals.where(
      (g) => g.metricType.startsWith('MEAL_') && g.windowStart != null && g.windowStart!.isNotEmpty,
    );

    final now = tz.TZDateTime.now(tz.local);
    int id = 100;
    for (final g in mealGoals) {
      final parts = g.windowStart!.split(':');
      final hour = int.tryParse(parts[0]) ?? 8;
      final minute = parts.length > 1 ? (int.tryParse(parts[1]) ?? 0) : 0;
      var fireTime = tz.TZDateTime(tz.local, now.year, now.month, now.day, hour, minute);
      if (fireTime.isBefore(now)) {
        fireTime = fireTime.add(const Duration(days: 1));
      }
      await _notifications.zonedSchedule(
        id++,
        g.title,
        'Configured window: ${g.windowStart?.substring(0, 5)} - ${g.windowEnd?.substring(0, 5) ?? ''}',
        fireTime,
        const NotificationDetails(
          android: AndroidNotificationDetails(
            'meal_reminders',
            'Meal Reminders',
            channelDescription: 'Server-configured meal window reminders',
            importance: Importance.defaultImportance,
            priority: Priority.defaultPriority,
          ),
        ),
        androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
        uiLocalNotificationDateInterpretation: UILocalNotificationDateInterpretation.absoluteTime,
        matchDateTimeComponents: DateTimeComponents.time,
      );
      scheduled++;
    }
    return scheduled;
  }

  /// Safely read today's steps and sleep from Android Health Connect; never blocks manual fallback.
  Future<HealthSyncResult> readTodayFromHealthConnect() async {
    try {
      final health = Health();
      await health.configure();
      final types = [HealthDataType.STEPS, HealthDataType.SLEEP_ASLEEP];
      final granted = await health.requestAuthorization(types);
      if (!granted) {
        return const HealthSyncResult(
          available: false,
          statusMessage: 'Health Connect permission declined — manual logging remains active.',
        );
      }

      final now = DateTime.now();
      final midnight = DateTime(now.year, now.month, now.day);
      final steps = await health.getTotalStepsInInterval(midnight, now);

      double sleepHours = 0;
      final sleepPoints = await health.getHealthDataFromTypes(
        types: [HealthDataType.SLEEP_ASLEEP],
        startTime: now.subtract(const Duration(hours: 24)),
        endTime: now,
      );
      for (final p in sleepPoints) {
        var mins = p.dateTo.difference(p.dateFrom).inMinutes;
        if (mins <= 0 && p.value is NumericHealthValue) {
          mins = (p.value as NumericHealthValue).numericValue.toInt();
        }
        if (mins > 0) sleepHours += mins / 60.0;
      }

      return HealthSyncResult(
        available: true,
        statusMessage: 'Synced via Android Health Connect',
        steps: steps,
        sleepHours: sleepHours > 0 ? double.parse(sleepHours.toStringAsFixed(1)) : null,
      );
    } catch (_) {
      return const HealthSyncResult(
        available: false,
        statusMessage: 'Health Connect unavailable on this device — manual fallback active.',
      );
    }
  }
}

final HealthAndRemindersService healthService = HealthAndRemindersService();
