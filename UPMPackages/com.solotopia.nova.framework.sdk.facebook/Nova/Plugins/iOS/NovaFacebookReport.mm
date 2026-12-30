/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NovaFacebookReport.mm
 * author:    Solotopia
 * created:   2026/12/22
 * descrip:   读取 Meta SDK 已生成的匿名安装标识
 ***************************************************************/

#import <FBSDKCoreKit/FBSDKAppEvents.h>
#import <Foundation/Foundation.h>
#include <string.h>

// 返回值由 IL2CPP 按原生字符串释放，不能直接返回 NSString 内部的指针。
extern "C" char *NovaFacebookReportAnonymousId(void)
{
    return strdup((FBSDKAppEvents.shared.anonymousID ?: @"").UTF8String);
}
