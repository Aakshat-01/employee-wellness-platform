import 'dart:math';
import 'package:material_ui/material_ui.dart';
import 'models.dart';

class AppColors {
  static const canvas = Color(0xFFF6F8F9);
  static const surface = Color(0xFFFFFFFF);
  static const subtle = Color(0xFFF0F4F5);
  static const darkHeader = Color(0xFF0D2329);
  static const border = Color(0xFFDCE3E6);
  static const textPrimary = Color(0xFF111C21);
  static const textSecondary = Color(0xFF475962);
  static const textMuted = Color(0xFF6E8089);
  static const brand = Color(0xFF0F766E);
  static const brandTint = Color(0xFFE6F4F2);
  static const successText = Color(0xFF15803D);
  static const successBg = Color(0xFFECFDF3);
  static const warnText = Color(0xFFB45309);
  static const warnBg = Color(0xFFFEF3C7);
  static const dangerText = Color(0xFFB91C1C);
  static const dangerBg = Color(0xFFFEF2F2);
  static const infoText = Color(0xFF0369A1);
  static const infoBg = Color(0xFFE0F2FE);
}

ThemeData buildAppTheme() {
  return ThemeData(
    useMaterial3: true,
    scaffoldBackgroundColor: AppColors.canvas,
    colorScheme: const ColorScheme.light(
      primary: AppColors.brand,
      surface: AppColors.surface,
      error: AppColors.dangerText,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: AppColors.surface,
      foregroundColor: AppColors.textPrimary,
      elevation: 0,
      surfaceTintColor: Colors.transparent,
    ),
    cardTheme: CardThemeData(
      color: AppColors.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: const BorderSide(color: AppColors.border),
      ),
    ),
  );
}

class ProgressRing extends StatelessWidget {
  final double percentage;
  final double size;

  const ProgressRing({super.key, required this.percentage, this.size = 44});

  @override
  Widget build(BuildContext context) {
    final pct = clampPercent(percentage);
    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        alignment: Alignment.center,
        children: [
          CustomPaint(
            size: Size(size, size),
            painter: _RingPainter(pct / 100.0),
          ),
          Text(
            '$pct',
            style: TextStyle(fontSize: size * 0.27, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
        ],
      ),
    );
  }
}

class _RingPainter extends CustomPainter {
  final double progress;
  const _RingPainter(this.progress);

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = (size.width - 5) / 2;
    final trackPaint = Paint()
      ..color = const Color(0xFFE2E8EA)
      ..strokeWidth = 4
      ..style = PaintingStyle.stroke;
    final activePaint = Paint()
      ..color = AppColors.brand
      ..strokeWidth = 4
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;
    canvas.drawCircle(center, radius, trackPaint);
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      -pi / 2,
      2 * pi * progress.clamp(0.0, 1.0),
      false,
      activePaint,
    );
  }

  @override
  bool shouldRepaint(covariant _RingPainter oldDelegate) => oldDelegate.progress != progress;
}

class SourceBadge extends StatelessWidget {
  final String dataSource;

  const SourceBadge({super.key, required this.dataSource});

  @override
  Widget build(BuildContext context) {
    final isAuto = isAutoMeasuredSource(dataSource);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: isAuto ? AppColors.infoBg : const Color(0xFFF1F5F7),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: isAuto ? const Color(0xFF7DD3FC) : const Color(0xFFCBD5E1)),
      ),
      child: Text(
        isAuto ? 'Auto-Measured' : 'Manual Entry',
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          color: isAuto ? AppColors.infoText : AppColors.textSecondary,
        ),
      ),
    );
  }
}

class StatusBadge extends StatelessWidget {
  final String status;

  const StatusBadge({super.key, required this.status});

  @override
  Widget build(BuildContext context) {
    final u = status.toUpperCase();
    Color bg = AppColors.subtle;
    Color fg = AppColors.textSecondary;
    if (['ACTIVE', 'PRESENT', 'APPROVED'].contains(u)) {
      bg = AppColors.successBg;
      fg = AppColors.successText;
    } else if (['PENDING', 'LATE'].contains(u)) {
      bg = AppColors.warnBg;
      fg = AppColors.warnText;
    } else if (['REJECTED', 'ABSENT'].contains(u)) {
      bg = AppColors.dangerBg;
      fg = AppColors.dangerText;
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(999)),
      child: Text(status, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: fg)),
    );
  }
}

class AwardCoinBadge extends StatelessWidget {
  final String tier;

  const AwardCoinBadge({super.key, required this.tier});

  @override
  Widget build(BuildContext context) {
    final u = tier.toUpperCase();
    Color bg = const Color(0xFFE2E8F0);
    Color fg = const Color(0xFF334155);
    if (u.contains('GOLD')) {
      bg = const Color(0xFFFDE68A);
      fg = const Color(0xFF92400E);
    } else if (u.contains('DIAMOND')) {
      bg = const Color(0xFFCFFAFE);
      fg = const Color(0xFF0E7490);
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(999)),
      child: Text(tier, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: fg)),
    );
  }
}

class AppBanner extends StatelessWidget {
  final String? message;
  final bool isError;

  const AppBanner({super.key, this.message, this.isError = false});

  @override
  Widget build(BuildContext context) {
    if (message == null || message!.isEmpty) return const SizedBox.shrink();
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isError ? AppColors.dangerBg : AppColors.successBg,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: isError ? const Color(0xFFFECACA) : const Color(0xFFBBF7D0)),
      ),
      child: Text(
        message!,
        style: TextStyle(fontSize: 13, color: isError ? AppColors.dangerText : AppColors.successText),
      ),
    );
  }
}

class EmptyStateView extends StatelessWidget {
  final String title;
  final String subtitle;

  const EmptyStateView({super.key, required this.title, required this.subtitle});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(
        color: AppColors.subtle,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        children: [
          Text(title, style: const TextStyle(fontWeight: FontWeight.w600, color: AppColors.textPrimary)),
          const SizedBox(height: 4),
          Text(subtitle, textAlign: TextAlign.center, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
        ],
      ),
    );
  }
}
