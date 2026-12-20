import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:employee_wellness_app/models.dart';
import 'package:employee_wellness_app/widgets.dart';

void main() {
  group('Wellness Score & Challenge Tier Engine Unit Tests', () {
    test('calculateWellnessScore averages clamped completion ratios to percentage', () {
      expect(calculateWellnessScore([]), 0.0);
      // Mix of partial and over-100% completion (clamped at 1.0)
      expect(calculateWellnessScore([1.0, 0.5, 1.5, 0.0]), 62.5);
      expect(calculateWellnessScore([1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]), 100.0);
    });

    test('evaluateChallengeTierPreview enforces Day 4, Day 6, and Day 13 tiers', () {
      // Day 4 Plate Method photo counts
      expect(evaluateChallengeTierPreview(proofType: 'PHOTO', value: 0), 'NONE');
      expect(evaluateChallengeTierPreview(proofType: 'PHOTO', value: 1), 'SILVER');
      expect(evaluateChallengeTierPreview(proofType: 'PHOTO', value: 2), 'GOLD');
      expect(evaluateChallengeTierPreview(proofType: 'PHOTO', value: 3), 'DIAMOND');

      // Day 6 Plank duration (minutes)
      final plankRules = {'silver_min': 1, 'gold_min': 2, 'diamond_min': 3};
      expect(evaluateChallengeTierPreview(proofType: 'DURATION_MINUTES', value: 0.5, rewardRules: plankRules), 'NONE');
      expect(evaluateChallengeTierPreview(proofType: 'DURATION_MINUTES', value: 1, rewardRules: plankRules), 'SILVER');
      expect(evaluateChallengeTierPreview(proofType: 'DURATION_MINUTES', value: 2, rewardRules: plankRules), 'GOLD');
      expect(evaluateChallengeTierPreview(proofType: 'DURATION_MINUTES', value: 3, rewardRules: plankRules), 'DIAMOND');

      // Day 13 Fasting hours
      final fastRules = {'silver_min': 12, 'gold_min': 14, 'diamond_min': 16};
      expect(evaluateChallengeTierPreview(proofType: 'FASTING_HOURS', value: 10, rewardRules: fastRules), 'NONE');
      expect(evaluateChallengeTierPreview(proofType: 'FASTING_HOURS', value: 12, rewardRules: fastRules), 'SILVER');
      expect(evaluateChallengeTierPreview(proofType: 'FASTING_HOURS', value: 14, rewardRules: fastRules), 'GOLD');
      expect(evaluateChallengeTierPreview(proofType: 'FASTING_HOURS', value: 16, rewardRules: fastRules), 'DIAMOND');
    });

    test('source attribution distinguishes Auto-Measured from Manual Entry', () {
      expect(isAutoMeasuredSource('AUTO_HEALTH_CONNECT'), isTrue);
      expect(isAutoMeasuredSource('AUTO_DEVICE_SENSOR'), isTrue);
      expect(isAutoMeasuredSource('MANUAL'), isFalse);
      expect(formatSourceLabel('AUTO_HEALTH_CONNECT'), contains('Auto-Measured'));
      expect(formatSourceLabel('MANUAL'), 'Manual Entry');
    });

    test('WellnessGoal parses server-configured targets and meal windows dynamically', () {
      final goal = WellnessGoal.fromJson({
        'id': 'goal-1',
        'scope': 'DEPARTMENT',
        'metric_type': 'MEAL_DINNER',
        'title': 'Dinner Reminder',
        'target_value': '1',
        'unit': 'meal',
        'period': 'DAILY',
        'window_start': '19:00:00',
        'window_end': '21:00:00',
      });
      expect(goal.scope, 'DEPARTMENT');
      expect(goal.metricType, 'MEAL_DINNER');
      expect(goal.targetValue, 1.0);
      expect(goal.windowStart, '19:00:00');
      expect(goal.windowEnd, '21:00:00');
    });
  });

  group('Design System & Source Badge Widget Tests', () {
    testWidgets('SourceBadge visibly distinguishes Auto-Measured and Manual Entry', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          theme: buildAppTheme(),
          home: const Scaffold(
            body: Column(
              children: [
                SourceBadge(dataSource: 'AUTO_HEALTH_CONNECT'),
                SourceBadge(dataSource: 'MANUAL'),
              ],
            ),
          ),
        ),
      );

      expect(find.text('Auto-Measured'), findsOneWidget);
      expect(find.text('Manual Entry'), findsOneWidget);
    });

    testWidgets('ProgressRing and AwardCoinBadge render server percentages and tiers', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          theme: buildAppTheme(),
          home: const Scaffold(
            body: Column(
              children: [
                ProgressRing(percentage: 86.4),
                AwardCoinBadge(tier: 'DIAMOND'),
                EmptyStateView(
                  title: 'No logs yet',
                  subtitle: 'Manual fallback remains available.',
                ),
              ],
            ),
          ),
        ),
      );

      expect(find.text('86'), findsOneWidget);
      expect(find.text('DIAMOND'), findsOneWidget);
      expect(find.text('Manual fallback remains available.'), findsOneWidget);
    });
  });
}
