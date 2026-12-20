import 'package:material_ui/material_ui.dart';

import 'api_client.dart';
import 'health_sync.dart';
import 'models.dart';
import 'screens/auth_home_screens.dart';
import 'widgets.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await healthService.initNotifications();
  runApp(const EmployeeWellnessApp());
}

class EmployeeWellnessApp extends StatefulWidget {
  const EmployeeWellnessApp({super.key});

  @override
  State<EmployeeWellnessApp> createState() => _EmployeeWellnessAppState();
}

class _EmployeeWellnessAppState extends State<EmployeeWellnessApp> {
  bool _checkingSession = true;
  MePayload? _me;

  @override
  void initState() {
    super.initState();
    _restoreSession();
  }

  Future<void> _restoreSession() async {
    try {
      final token = await apiClient.getAccessToken();
      if (token != null && token.isNotEmpty && apiClient.isConfigured) {
        final data = await apiClient.request('/auth/me') as Map<String, dynamic>;
        if (mounted) {
          setState(() {
            _me = MePayload.fromJson(data);
            _checkingSession = false;
          });
          return;
        }
      }
    } catch (_) {
      await apiClient.clearTokens();
    }
    if (mounted) {
      setState(() => _checkingSession = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Employee Wellness Platform',
      debugShowCheckedModeBanner: false,
      theme: buildAppTheme(),
      home: _checkingSession
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : _me == null
              ? LoginScreen(onLoggedIn: (me) => setState(() => _me = me))
              : MainShell(
                  me: _me!,
                  onLoggedOut: () => setState(() => _me = null),
                ),
    );
  }
}
