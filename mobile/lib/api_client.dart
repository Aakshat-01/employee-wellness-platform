import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

class ApiException implements Exception {
  final int statusCode;
  final String code;
  final String message;

  const ApiException(this.statusCode, this.code, this.message);

  @override
  String toString() => message;
}

class ApiClient {
  static const String rawBaseUrl = String.fromEnvironment('API_BASE_URL');
  static const _kAccessKey = 'ewp_access_token';
  static const _kRefreshKey = 'ewp_refresh_token';

  final FlutterSecureStorage _storage = const FlutterSecureStorage();
  Future<bool>? _refreshFuture;

  bool get isConfigured => rawBaseUrl.trim().isNotEmpty;

  String get apiV1 {
    final cleaned = rawBaseUrl.trim().replaceAll(RegExp(r'/+$'), '');
    return '$cleaned/api/v1';
  }

  Future<String?> getAccessToken() => _storage.read(key: _kAccessKey);
  Future<String?> getRefreshToken() => _storage.read(key: _kRefreshKey);

  Future<void> saveTokens(String access, String refresh) async {
    await _storage.write(key: _kAccessKey, value: access);
    await _storage.write(key: _kRefreshKey, value: refresh);
  }

  Future<void> clearTokens() async {
    await _storage.delete(key: _kAccessKey);
    await _storage.delete(key: _kRefreshKey);
  }

  void _ensureConfigured() {
    if (!isConfigured) {
      throw const ApiException(
        0,
        'API_BASE_URL_MISSING',
        'API_BASE_URL was not provided at build time (--dart-define=API_BASE_URL=...).',
      );
    }
  }

  ApiException _parseError(http.Response res) {
    try {
      final decoded = jsonDecode(res.body);
      if (decoded is Map<String, dynamic>) {
        final err = decoded['error'];
        if (err is Map<String, dynamic>) {
          return ApiException(
            res.statusCode,
            err['code']?.toString() ?? 'HTTP_${res.statusCode}',
            err['message']?.toString() ?? 'Request failed',
          );
        }
        if (decoded['detail'] != null) {
          return ApiException(res.statusCode, 'HTTP_${res.statusCode}', decoded['detail'].toString());
        }
      }
    } catch (_) {}
    return ApiException(res.statusCode, 'HTTP_${res.statusCode}', 'Request failed (${res.statusCode})');
  }

  Future<bool> _tryRefresh() {
    _refreshFuture ??= () async {
      final refresh = await getRefreshToken();
      if (refresh == null || refresh.isEmpty) return false;
      final res = await http.post(
        Uri.parse('$apiV1/auth/refresh'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'refresh_token': refresh}),
      );
      if (res.statusCode != 200) {
        await clearTokens();
        return false;
      }
      final data = jsonDecode(res.body) as Map<String, dynamic>;
      await saveTokens(data['access_token'].toString(), data['refresh_token'].toString());
      return true;
    }()
        .whenComplete(() => _refreshFuture = null);
    return _refreshFuture!;
  }

  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Object? body,
    bool retry = true,
  }) async {
    _ensureConfigured();
    final access = await getAccessToken();
    final headers = <String, String>{};
    if (body != null) headers['Content-Type'] = 'application/json';
    if (access != null && access.isNotEmpty) headers['Authorization'] = 'Bearer $access';

    final uri = Uri.parse('$apiV1$path');
    late http.Response res;
    if (method == 'GET') {
      res = await http.get(uri, headers: headers);
    } else if (method == 'POST') {
      res = await http.post(uri, headers: headers, body: body != null ? jsonEncode(body) : null);
    } else if (method == 'PATCH') {
      res = await http.patch(uri, headers: headers, body: body != null ? jsonEncode(body) : null);
    } else {
      throw ApiException(400, 'UNSUPPORTED_METHOD', 'Unsupported HTTP method $method');
    }

    if (res.statusCode == 401 && retry) {
      final refreshed = await _tryRefresh();
      if (refreshed) {
        return request(path, method: method, body: body, retry: false);
      }
    }

    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw _parseError(res);
    }
    if (res.statusCode == 204 || res.body.isEmpty) return null;
    return jsonDecode(res.body);
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    _ensureConfigured();
    final res = await http.post(
      Uri.parse('$apiV1/auth/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email.trim(), 'password': password}),
    );
    if (res.statusCode != 200) throw _parseError(res);
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    final user = data['user'] as Map<String, dynamic>;
    if (user['role'] == 'SUPER_ADMIN') {
      throw const ApiException(
        403,
        'SUPER_ADMIN_PORTAL_ONLY',
        'Super Admin accounts must use the isolated Super Admin Portal.',
      );
    }
    await saveTokens(data['access_token'].toString(), data['refresh_token'].toString());
    return data;
  }

  Future<void> logout() async {
    final refresh = await getRefreshToken();
    try {
      if (isConfigured && (await getAccessToken()) != null) {
        await request('/auth/logout', method: 'POST', body: {'refresh_token': refresh}, retry: false);
      }
    } catch (_) {
    } finally {
      await clearTokens();
    }
  }

  Future<Map<String, dynamic>> completeChallengeTask({
    required String challengeId,
    required String taskId,
    double? proofValue,
    String? proofText,
    String? taggedEmployeeId,
    String? filePath,
  }) async {
    _ensureConfigured();
    var access = await getAccessToken();
    Future<http.StreamedResponse> sendOnce(String? token) async {
      final req = http.MultipartRequest(
        'POST',
        Uri.parse('$apiV1/challenges/$challengeId/tasks/$taskId/complete'),
      );
      if (token != null) req.headers['Authorization'] = 'Bearer $token';
      if (proofValue != null) req.fields['proof_value'] = proofValue.toString();
      if (proofText != null && proofText.isNotEmpty) req.fields['proof_text'] = proofText;
      if (taggedEmployeeId != null && taggedEmployeeId.isNotEmpty) req.fields['tagged_employee_id'] = taggedEmployeeId;
      if (filePath != null && filePath.isNotEmpty) {
        req.files.add(await http.MultipartFile.fromPath('proof_file', filePath));
      }
      return req.send();
    }

    var streamed = await sendOnce(access);
    if (streamed.statusCode == 401 && await _tryRefresh()) {
      access = await getAccessToken();
      streamed = await sendOnce(access);
    }
    final res = await http.Response.fromStream(streamed);
    if (res.statusCode < 200 || res.statusCode >= 300) throw _parseError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }
}

final ApiClient apiClient = ApiClient();
