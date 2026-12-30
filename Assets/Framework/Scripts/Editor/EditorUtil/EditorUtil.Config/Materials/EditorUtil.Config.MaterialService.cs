/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  EditorUtil.Config.MaterialService.cs
 * author:    Nova
 * created:   2026/12/10
 * descrip:   在线物料的只读令牌取数和应用身份核对
 ***************************************************************/

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using NovaFramework.Runtime;
using UnityEditor;
using UnityEditor.Build;

namespace NovaFramework.Editor
{
    public static partial class EditorUtil
    {
        public static partial class Config
        {
            /// <summary>
            /// 在编辑器读取令牌所属项目的最新双服交付，限制响应体积并禁止携带凭据跳转。
            /// </summary>
            internal static class MaterialService
            {
                private const int MaxBytes = 10 * 1024 * 1024;
                private static readonly Regex ProjectId = new Regex(@"\A[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\z", RegexOptions.CultureInvariant);
                private static readonly HttpClient Client = CreateClient(CreateHandler());

                /// <summary>
                /// 只在服务明确拒绝当前凭据时暂停自动获取，连接失败和未发布不影响下次尝试。
                /// </summary>
                internal sealed class TokenRejectedException : InvalidOperationException
                {
                    internal TokenRejectedException(string message) : base(message) { }
                }

                /// <summary>
                /// 核对只读令牌的请求头格式，提示中不包含用户输入。
                /// </summary>
                internal static void ValidateToken(string token)
                {
                    if (string.IsNullOrEmpty(token) || token.Length > 4096 || token.Any(c => c <= ' ' || c >= 127 || c == ','))
                        throw new InvalidOperationException("请填写有效的项目读取令牌，令牌中不能有空格或换行。");
                }

                internal sealed class Project
                {
                    internal string Id;
                    internal string Name;
                    internal Dictionary<string, string> Identifiers;
                }

                internal sealed class Receipt
                {
                    internal Project Project;
                    internal DateTimeOffset PublishedAt;
                    internal string[] Platforms;
                    internal JObject Materials;
                }

                /// <summary>
                /// 只允许 HTTPS 服务根地址和本机 HTTP 回环地址，令牌只可放在请求头中。
                /// </summary>
                internal static Uri Origin(string value)
                {
                    if (!Uri.TryCreate(value?.Trim(), UriKind.Absolute, out var uri) || uri.AbsolutePath != "/" ||
                        uri.UserInfo.Length != 0 || uri.Query.Length != 0 || uri.Fragment.Length != 0 ||
                        (uri.Scheme != Uri.UriSchemeHttps && (uri.Scheme != Uri.UriSchemeHttp ||
                         !(uri.Host.Equals("localhost", StringComparison.OrdinalIgnoreCase) ||
                          IPAddress.TryParse(uri.DnsSafeHost.Trim('[', ']'), out var ip) && IPAddress.IsLoopback(ip)))))
                        throw new InvalidOperationException("物料服务连接设置无效，请联系研发。");
                    return uri;
                }

                /// <summary>
                /// 用只读令牌向固定入口获取所属项目的最新双服物料，项目身份由服务端随交付返回。
                /// </summary>
                internal static async Task<Receipt> LatestAsync(Uri origin, string token, CancellationToken cancel, string certificateSha256 = null)
                {
                    var body = await GetAsync(origin, token, cancel, certificateSha256).ConfigureAwait(false);
                    return ParseReceipt(body);
                }

                /// <summary>
                /// 核验项目身份、所含平台和发布时间，提取仅用于当前差异预览的交付正文。
                /// </summary>
                internal static Receipt ParseReceipt(JObject body)
                {
                    var project = ParseProject(body);
                    if (body["publishedAt"]?.Type != JTokenType.String || !DateTimeOffset.TryParse((string)body["publishedAt"],
                        CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out var at) || !(body["materials"] is JObject materials) ||
                        (string)materials["format"] != "nova-materials-wizard/v4" || !(materials["scope"]?["platforms"] is JArray platforms) ||
                        platforms.Any(p => p.Type != JTokenType.String)) throw InvalidResponse();
                    return new Receipt { Project = project, PublishedAt = at, Platforms = platforms.Values<string>().ToArray(),
                        Materials = materials };
                }

                private static Project ParseProject(JToken source)
                {
                    if (!(source is JObject json) || json["projectId"]?.Type != JTokenType.String ||
                        !ProjectId.IsMatch((string)json["projectId"]) || json["projectName"]?.Type != JTokenType.String ||
                        string.IsNullOrWhiteSpace((string)json["projectName"]) || !(json["applicationIdentifiers"] is JObject ids) ||
                        ids.Properties().Any(p => p.Value.Type != JTokenType.String || string.IsNullOrWhiteSpace((string)p.Value))) throw InvalidResponse();
                    return new Project { Id = (string)json["projectId"], Name = (string)json["projectName"],
                        Identifiers = ids.Properties().ToDictionary(p => p.Name, p => (string)p.Value, StringComparer.Ordinal) };
                }

                /// <summary>
                /// 将项目登记包标识与所选 Master 的移动平台逐项比对；纯 WebGL 项目按只读令牌定位。
                /// </summary>
                internal static void VerifyTarget(ConfigMasterSO master, Receipt receipt)
                {
                    if (master == null) throw new InvalidOperationException("当前 ConfigMaster 已关闭，请重新打开导入窗口。");
                    var platforms = master.GetAllEntries().Where(e => e != null).Select(e => e.Platform)
                        .Where(p => receipt.Platforms.Contains(p.ToString())).Distinct().ToArray();
                    if (platforms.Length == 0) throw new InvalidOperationException("本次交付的平台与目标 ConfigMaster 没有交集。");
                    foreach (var platform in platforms.Where(p => p == PlatformType.Android || p == PlatformType.iOS))
                    {
                        string name = platform.ToString();
                        var target = platform == PlatformType.Android ? NamedBuildTarget.Android : NamedBuildTarget.iOS;
                        string local = PlayerSettings.GetApplicationIdentifier(target);
                        if (!receipt.Project.Identifiers.TryGetValue(name, out string online) || string.IsNullOrWhiteSpace(local) ||
                            !string.Equals(online, local, StringComparison.Ordinal))
                            throw new InvalidOperationException(name + " 的应用标识与项目登记不匹配，请核对项目只读令牌、后台登记和 Player Settings。");
                    }
                }

                private static InvalidDataException InvalidResponse() =>
                    new InvalidDataException("物料服务返回的项目身份、发布时间或交付格式无效。");

                /// <summary>
                /// 所有物料请求都禁用 Cookie 和重定向，避免身份凭据被带往其他服务。
                /// </summary>
                private static HttpClientHandler CreateHandler() => new HttpClientHandler {
                    AllowAutoRedirect = false, UseCookies = false,
                    AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate
                };

                /// <summary>
                /// 每次请求由带取消的截止时间控制超时，传入的处理器交由客户端释放。
                /// </summary>
                private static HttpClient CreateClient(HttpClientHandler handler) =>
                    new HttpClient(handler) { Timeout = Timeout.InfiniteTimeSpan };

                /// <summary>
                /// 核对 TLS 回调报告的请求来源。原生 Unity 的 Mono 只返回相对形式的主机名；
                /// 此时协议和端口由单次请求的专用处理器、固定目标及禁用重定向保证。
                /// </summary>
                internal static bool MatchesHandshakeSource(Uri endpoint, Uri reported)
                {
                    if (reported == null) return false;
                    if (reported.IsAbsoluteUri)
                        return Uri.Compare(endpoint, reported, UriComponents.SchemeAndServer, UriFormat.UriEscaped,
                            StringComparison.OrdinalIgnoreCase) == 0;
                    return string.Equals(reported.OriginalString, endpoint.DnsSafeHost, StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(reported.OriginalString, endpoint.Host, StringComparison.OrdinalIgnoreCase);
                }

                /// <summary>
                /// 对当前来源的叶证书逐项核对指纹、有效期、服务端用途及系统提供的主机名和证书链结果。
                /// 项目登记的自签证书可缺少受信任根，其他验证错误仍会阻止发送物料请求。
                /// </summary>
                internal static string PinnedCertificateError(X509Certificate2 certificate, string expectedSha256,
                    SslPolicyErrors errors, X509ChainStatus[] chainStatus, DateTime utcNow)
                {
                    if (certificate == null || (errors & SslPolicyErrors.RemoteCertificateNotAvailable) != 0)
                        return "物料服务没有提供 HTTPS 证书。";
                    if ((errors & SslPolicyErrors.RemoteCertificateNameMismatch) != 0)
                        return "物料服务的 HTTPS 证书名称不匹配，请联系研发。";
                    if (utcNow < certificate.NotBefore.ToUniversalTime() || utcNow > certificate.NotAfter.ToUniversalTime())
                        return "物料服务的 HTTPS 证书尚未生效或已经过期。";
                    using var sha256 = SHA256.Create();
                    string actual = BitConverter.ToString(sha256.ComputeHash(certificate.RawData)).Replace("-", "");
                    if (!string.Equals(expectedSha256, actual, StringComparison.OrdinalIgnoreCase))
                        return "物料服务的 HTTPS 证书指纹不匹配，请联系研发。";
                    foreach (var extension in certificate.Extensions)
                    {
                        if (extension is X509BasicConstraintsExtension basic && basic.CertificateAuthority ||
                            extension is X509EnhancedKeyUsageExtension usage && !usage.EnhancedKeyUsages.Cast<Oid>()
                                .Any(oid => oid.Value == "1.3.6.1.5.5.7.3.1" || oid.Value == "2.5.29.37.0") ||
                            extension is X509KeyUsageExtension key && (key.KeyUsages & (X509KeyUsageFlags.DigitalSignature |
                                X509KeyUsageFlags.KeyEncipherment | X509KeyUsageFlags.KeyAgreement)) == 0)
                            return "物料服务的证书用途不支持 HTTPS 服务端认证。";
                    }
                    if (errors == SslPolicyErrors.None) return null;
                    const X509ChainStatusFlags allowed = X509ChainStatusFlags.UntrustedRoot | X509ChainStatusFlags.PartialChain;
                    if (errors == SslPolicyErrors.RemoteCertificateChainErrors && chainStatus != null &&
                        chainStatus.Any(s => (s.Status & allowed) != 0) && chainStatus.All(s => (s.Status & ~allowed) == 0))
                        return null;
                    return "物料服务的 HTTPS 证书链验证失败，请核对签发链及其有效性。";
                }

                /// <summary>
                /// 区分服务器证书和传输故障，提示只包含本地诊断原因。
                /// </summary>
                private static string TransportError(Exception error)
                {
                    for (var inner = error; inner != null; inner = inner.InnerException)
                    {
                        if (inner is AuthenticationException || inner is WebException web &&
                            (web.Status == WebExceptionStatus.TrustFailure || web.Status == WebExceptionStatus.SecureChannelFailure))
                            return "物料服务的 HTTPS 连接验证失败，请联系研发检查证书。";
                    }
                    return "无法连接物料服务，请检查网络连接后重试。";
                }

                /// <summary>
                /// 读取固定来源的单次 JSON；显式指纹使用独立请求处理器，以便证书轮换或切换项目后重新握手。
                /// </summary>
                private static async Task<JObject> GetAsync(Uri origin, string token, CancellationToken cancel,
                    string certificateSha256)
                {
                    ValidateToken(token);
                    var endpoint = new Uri(Origin(origin.AbsoluteUri), "api/nova-materials/v1/deliveries/latest");
                    string certificateError = null;
                    HttpClient pinned = null;
                    if (certificateSha256 != null)
                    {
                        if (endpoint.Scheme != Uri.UriSchemeHttps || !Regex.IsMatch(certificateSha256, @"\A[0-9A-Fa-f]{64}\z", RegexOptions.CultureInvariant))
                            throw new InvalidOperationException("物料证书指纹应绑定 HTTPS 地址并填写 64 位 SHA-256 十六进制值。");
                        var handler = CreateHandler();
                        handler.ServerCertificateCustomValidationCallback = (message, certificate, chain, errors) => {
                            if (!MatchesHandshakeSource(endpoint, message?.RequestUri))
                                certificateError = "物料服务的 HTTPS 来源校验失败，请联系研发。";
                            else
                            {
                                certificateError = "无法取得 HTTPS 证书校验结果，请检查证书是否完整。";
                                certificateError = PinnedCertificateError(certificate, certificateSha256, errors,
                                    chain?.ChainStatus, DateTime.UtcNow);
                            }
                            return certificateError == null;
                        };
                        pinned = CreateClient(handler);
                    }
                    using var pinnedLifetime = pinned;
                    using var request = new HttpRequestMessage(HttpMethod.Get, endpoint);
                    request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
                    request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
                    using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancel);
                    deadline.CancelAfter(TimeSpan.FromSeconds(15));
                    try
                    {
                        using var response = await (pinned ?? Client).SendAsync(request, HttpCompletionOption.ResponseHeadersRead, deadline.Token).ConfigureAwait(false);
                        if (response.StatusCode != HttpStatusCode.OK)
                        {
                            string message = (int)response.StatusCode switch {
                                401 => "令牌已过期或无效，请重新填写项目读取令牌。",
                                403 => "请使用仅属于一个项目的读取令牌，运营令牌无法用于导入。",
                                404 => "未找到项目或项目尚未发布物料。", 406 => "当前客户端不支持这份交付，请更新模块。",
                                409 => "项目登记已变化，请运营核对包标识并重新发布。",
                                _ => "读取物料失败，请稍后重试。"
                            };
                            string error = $"HTTP {(int)response.StatusCode} · {message}";
                            if (response.StatusCode == HttpStatusCode.Unauthorized || response.StatusCode == HttpStatusCode.Forbidden)
                                throw new TokenRejectedException(error);
                            throw new InvalidOperationException(error);
                        }
                        if (response.Content.Headers.ContentLength > MaxBytes) throw new InvalidDataException("物料响应超出 10 MiB。");
                        using var abort = deadline.Token.Register(response.Dispose);
                        using var stream = await response.Content.ReadAsStreamAsync().ConfigureAwait(false);
                        using var output = new MemoryStream();
                        var buffer = new byte[32768];
                        int count;
                        while ((count = await stream.ReadAsync(buffer, 0, buffer.Length, deadline.Token).ConfigureAwait(false)) != 0)
                        {
                            if (output.Length + count > MaxBytes) throw new InvalidDataException("物料响应超出 10 MiB。");
                            output.Write(buffer, 0, count);
                        }
                        try
                        {
                            string json = new UTF8Encoding(false, true).GetString(output.GetBuffer(), 0, (int)output.Length);
                            var body = SerializedPropertyValues.ParseDocument(json) as JObject ?? throw InvalidResponse();
                            UnityEngine.Debug.LogFormat(UnityEngine.LogType.Log, UnityEngine.LogOption.NoStacktrace, null,
                                "[Nova物料回包] 总大小 {0} 字节", output.Length);
                            return body;
                        }
                        catch (Exception e) when (e is JsonException || e is InvalidOperationException || e is DecoderFallbackException || e is FormatException)
                        { throw InvalidResponse(); }
                    }
                    catch (Exception) when (deadline.IsCancellationRequested && !cancel.IsCancellationRequested)
                    { throw new InvalidOperationException("物料请求超过 15 秒，请稍后重新获取。"); }
                    catch (HttpRequestException e) { throw new InvalidOperationException(certificateError ?? TransportError(e)); }
                }

            }
        }
    }
}
