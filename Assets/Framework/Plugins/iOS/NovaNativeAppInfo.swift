/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NovaNativeAppInfo.swift
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   只读获取 iOS 应用构建版本与系统 ATT 授权状态
 ***************************************************************/

import Foundation
import AppTrackingTransparency

/// 保留 CFBundleVersion 的点分段。返回独立的 UTF-8 副本，由 IL2CPP 的字符串封送释放。
@_cdecl("NovaNative_GetAppBuildNumber")
public func NovaNative_GetAppBuildNumber() -> UnsafeMutablePointer<CChar>?
{
    guard let number = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String else {
        return nil
    }
    return number.withCString { strdup($0) }
}

/// 返回系统当前的枚举值，不调用授权申请接口。旧系统使用 -1 表示不支持 ATT。
@_cdecl("NovaNative_GetAdvertisingTrackingStatus")
public func NovaNative_GetAdvertisingTrackingStatus() -> Int32
{
    guard #available(iOS 14.0, *) else { return -1 }
    return Int32(ATTrackingManager.trackingAuthorizationStatus.rawValue)
}
