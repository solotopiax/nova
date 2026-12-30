# Nova Framework - SDK - Google Sign-In

> 当前版本：`0.1.6`

Nova Google Sign-In SDK package for Unity. It provides a Nova adapter around
Google Sign-In on Android, returns Nova `AuthResult` values, and keeps
Android-specific native code inside this UPM package.

完整文档入口见 [Nova/Docs/INDEX.md](./Nova/Docs/INDEX.md)。

## 安装

在 **Nova → Open PlugPals → 外网仓库** 搜索 `com.solotopia.nova.framework.sdk.googlesignin`。本包需要 Nova Framework `0.7.27` 或更高版本。安装或升级 Framework 时会自动配置 Unity EDM。[包清单](package.json)

## What This Package Contains

- [Nova/**](Nova/): Nova-owned C# adapter layer, runtime plugin, configuration, data
  types, editor build processor, tests, and package documentation.
- [Core/Plugins/Android/**](Core/Plugins/Android/): Nova native Android bridge code that calls Android
  Credential Manager and Google Identity APIs.
- [Nova/Scripts/Editor/Dependencies/GoogleSignInDependencies.xml](Nova/Scripts/Editor/Dependencies/GoogleSignInDependencies.xml): Unity EDM
  dependency declarations for Android Gradle artifacts.

The package does not vendor Google or AndroidX dependency source code.

## Native Dependencies

Android Google Identity dependencies are resolved by Unity EDM through Gradle and
are not vendored as source in this package:

- `androidx.credentials:credentials:1.3.0`
- `androidx.credentials:credentials-play-services-auth:1.3.0`
- `com.google.android.gms:play-services-auth:21.1.1`
- `com.google.android.libraries.identity.googleid:googleid:1.1.1`

## Login Behavior

`GoogleSignInPlugin` implements Nova `IAuthPlugin` and returns an `AuthResult`.
On success, `AuthResult.Token` is the Google ID Token returned by the Android
platform flow. `CurrentUserData` keeps the latest `GoogleSignInUserData`
including `UserId`, `IdToken`, `Email`, `DisplayName`, and `AvatarUrl`.

Android uses Credential Manager with Google ID Token credentials. When
`FilterByAuthorizedAccounts` is enabled, the bridge first requests authorized
accounts and retries without that filter if the platform request fails.

Callers should treat ID Tokens as sensitive authentication material, send them
only to the server or authentication flow that verifies them, and avoid long-term
client-side caching of stale tokens.

## Configuration

首次接入时，在云端项目的 **在线获取物料** 中自动创建 Google 登录。物料发布后，在 Unity 中[导入网页客户端 ID](./Nova/Docs/GoogleSignInPluginConfig.md#在线获取物料)。

Configure `GoogleSignInPluginConfig` before Nova SDK initialization:

- `ClientId`: Android Google Sign-In web client ID used for ID Token requests.
- `RequestEmail`: requests email data when supported by the Android platform
  flow.
- `FilterByAuthorizedAccounts`: Android Credential Manager authorized-account
  filtering.
- `AutoSelectEnabled`: Android Credential Manager auto-select behavior.
- `AutoRestoreOnInitialize`: attempts to restore a previous Google sign-in
  during plugin initialization.

Public packages and sample configs must not include OAuth client secrets,
private signing material, provisioning profiles, or environment-specific service
files such as production `google-services.json` or `GoogleService-Info.plist`.
Client IDs are platform identifiers, not secrets, but release owners should
still confirm that sample values are intentional for public distribution.

## Open Source And Redistribution Status

The Google Sign-In package layer, [Nova/**](Nova/), and Nova bridge code under
[Core/Plugins/Android/**](Core/Plugins/Android/) are Solotopia/Nova content distributed under the
package license. Build-time dependencies resolved by Unity EDM keep their own
upstream licenses and terms; they are not relicensed as MIT by this package.

Public distribution of this package should retain [LICENSE.md](LICENSE.md) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). See [Nova/Docs/OpenSourceCompliance.md](Nova/Docs/OpenSourceCompliance.md) for the
current package-level compliance notes and release checks.

## Release Checklist

- Keep [LICENSE.md](LICENSE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) in the distributed package.
- Re-run dependency resolution and record the actual Android artifacts used by
  the release build.
- Recheck Google, AndroidX, Google Play, and Android policy requirements that
  apply at release time.
- Confirm public sample `ClientId` values are intentional public identifiers.
- Scan broader release inputs for OAuth client secrets, private keys, signing
  certificates, provisioning profiles, production service files, and other
  environment-specific material.
- Confirm privacy disclosures and account sign-out or deletion UX still match
  the current app release requirements.

## 跨包文档定位

本页链接相对于当前文件；独立包之间不假定相邻安装。先用 `UnityEditor.PackageManager.PackageInfo.GetAllRegisteredPackages()` 按下表精确包名查找，以该包的 `resolvedPath` 为根读取文档入口，再按包内相对链接进入目标。无 Editor 通道时使用当前有效 manifest 或解析工具给出的实际包位置。

| 包名 | 包内文档入口 | 本文引用的包内位置 |
|---|---|---|
| `com.solotopia.nova.framework` | `Docs/INDEX.md` | `Docs/Onboarding/PROJECT_STRUCTURE.md` |
