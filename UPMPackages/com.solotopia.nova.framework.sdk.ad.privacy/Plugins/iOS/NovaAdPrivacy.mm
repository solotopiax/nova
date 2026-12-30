/***************************************************************
 * (c) copyright 2026 - 2030, Solotopia
 * All Rights Reserved.
 * -------------------------------------------------------------
 * filename:  NovaAdPrivacy.mm
 * author:    Solotopia
 * created:   2026/12/11
 * descrip:   在 iOS 主线程调用官方 UMP 和 ATT
 ***************************************************************/

#import <AppTrackingTransparency/AppTrackingTransparency.h>
#import <UIKit/UIKit.h>
#import <UserMessagingPlatform/UserMessagingPlatform.h>
#include <stdint.h>

extern "C" UIViewController *UnityGetGLViewController(void);

typedef void (*NovaPrivacyCompletion)(int64_t ticket, int succeeded, int errorCode);

typedef struct {
    int status;
    int formAvailable;
    int canRequest;
    int privacyOptions;
    int gdprApplies;
    int purposeOne;
    uint64_t fingerprint;
} NovaPrivacySnapshot;

static UMPConsentForm *s_LoadedForm;
static int64_t s_LoadTicket;
static int64_t s_PresentingTicket;
static int64_t s_UpdateTicket;

/// 在 ARC 与非 ARC 的 Unity 导出中都正确持有加载表单。
static void SetLoadedForm(UMPConsentForm *form) {
#if !__has_feature(objc_arc)
    [form retain];
    [s_LoadedForm release];
#endif
    s_LoadedForm = form;
}

/// 只考虑当前应用的官方偏好值。
static NSString *ConsentValue(NSUserDefaults *defaults, NSString *key) {
    id value = [defaults objectForKey:key];
    if ([value isKindOfClass:[NSString class]]) return value;
    if ([value isKindOfClass:[NSNumber class]]) return [value stringValue];
    return nil;
}

/// 已知位值转成统一的三态信号。
static int BitValue(NSString *value) {
    if ([value isEqualToString:@"1"]) return 1;
    if ([value isEqualToString:@"0"]) return 0;
    return -1;
}

/// 获取当前 Unity 界面的呈现宿主。
static UIViewController *ForegroundPresenter(void) {
    if ([UIApplication sharedApplication].applicationState != UIApplicationStateActive) return nil;

    UIViewController *controller = UnityGetGLViewController();
    while (controller.presentedViewController && !controller.presentedViewController.isBeingDismissed)
        controller = controller.presentedViewController;
    return controller.viewIfLoaded.window ? controller : nil;
}

/// 在主队列串行刷新当前应用的 UMP 信息。仅开发构建的测试入口提供调试参数。
static void UpdateConsentInfo(int64_t ticket, NovaPrivacyCompletion completion, UMPDebugSettings *debug) {
    if (s_UpdateTicket) {
        completion(ticket, 0, INT32_MIN);
        return;
    }
    s_UpdateTicket = ticket;
    // 每轮独立创建请求，避免将调试覆盖带入其他请求。
    UMPRequestParameters *parameters = [UMPRequestParameters new];
    if (debug) parameters.debugSettings = debug;
    [UMPConsentInformation.sharedInstance requestConsentInfoUpdateWithParameters:parameters completionHandler:^(NSError *error) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (s_UpdateTicket != ticket) return;
            s_UpdateTicket = 0;
            completion(ticket, error == nil, error ? (int)error.code : INT32_MIN);
        });
    }];
#if !__has_feature(objc_arc)
    [parameters release];
#endif
}

extern "C" {
    /// 不查询历史 UMP 状态。缺失和非法值保留为未知，不能用来推断同意。
    void NovaAdPrivacyReadTrackingSignals(int *applies, int *purpose) {
        NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
        *applies = BitValue(ConsentValue(defaults, @"IABTCF_gdprApplies"));
        *purpose = -1;
        // 目的串必须由二进制字符组成，空值、错误类型和损坏的串均不能作为同意。
        id raw = [defaults objectForKey:@"IABTCF_PurposeConsents"];
        if (![raw isKindOfClass:[NSString class]]) return;
        NSString *purposes = (NSString *)raw;
        if (purposes.length == 0) return;
        for (NSUInteger i = 0; i < purposes.length; i++) {
            unichar bit = [purposes characterAtIndex:i];
            if (bit != '0' && bit != '1') return;
        }
        *purpose = [purposes characterAtIndex:0] == '1' ? 1 : 0;
    }

    /// 与请求提交使用同一主队列。过期回调不得释放新请求或写入新一轮表单。
    void NovaAdPrivacyExpireNetworkRequest(int64_t ticket) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (s_UpdateTicket == ticket) s_UpdateTicket = 0;
            if (s_LoadTicket == ticket) {
                s_LoadTicket = 0;
                SetLoadedForm(nil);
            }
        });
    }

    /// 托管字符串只在本次调用期间有效，切换到主队列前先复制测试设备哈希。
    void NovaAdPrivacyUpdateForTesting(int64_t ticket, NovaPrivacyCompletion completion, int geography, const char *deviceId) {
        // 异步任务只持有复制后的对象，不捕获托管缓冲区地址。
        NSString *identifier = deviceId ? [NSString stringWithUTF8String:deviceId] : nil;
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!identifier.length || (geography != UMPDebugGeographyEEA &&
                geography != UMPDebugGeographyRegulatedUSState && geography != UMPDebugGeographyOther)) {
                UpdateConsentInfo(ticket, completion, nil);
                return;
            }
            // 设备是否匹配由 Google 校验，模拟地区不改变 ATT 状态。
            UMPDebugSettings *debug = [UMPDebugSettings new];
            debug.testDeviceIdentifiers = @[identifier];
            debug.geography = (UMPDebugGeography)geography;
            UpdateConsentInfo(ticket, completion, debug);
#if !__has_feature(objc_arc)
            [debug release];
#endif
        });
    }

    /// 读取当前官方状态，供 Unity 主线程编排广告许可。
    void NovaAdPrivacyRead(NovaPrivacySnapshot *snapshot) {
        void (^read)(void) = ^{
            UMPConsentInformation *consent = UMPConsentInformation.sharedInstance;
            NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
            NSString *tc = ConsentValue(defaults, @"IABTCF_TCString");
            NSString *additional = ConsentValue(defaults, @"IABTCF_AddtlConsent");
            NSString *gpp = ConsentValue(defaults, @"IABGPP_HDR_GppString");
            // GPP 节编号只用于识别选择变化，不推断用户所在州。
            NSString *sections = ConsentValue(defaults, @"IABGPP_GppSID");
            NSString *us = ConsentValue(defaults, @"IABUSPrivacy_String");
            switch (consent.consentStatus) {
                case UMPConsentStatusNotRequired: snapshot->status = 1; break;
                case UMPConsentStatusRequired: snapshot->status = 2; break;
                case UMPConsentStatusObtained: snapshot->status = 3; break;
                default: snapshot->status = 0; break;
            }
            snapshot->formAvailable = consent.formStatus == UMPFormStatusAvailable;
            snapshot->canRequest = consent.canRequestAds;
            switch (consent.privacyOptionsRequirementStatus) {
                case UMPPrivacyOptionsRequirementStatusRequired: snapshot->privacyOptions = 1; break;
                case UMPPrivacyOptionsRequirementStatusNotRequired: snapshot->privacyOptions = 0; break;
                default: snapshot->privacyOptions = -1; break;
            }
            NovaAdPrivacyReadTrackingSignals(&snapshot->gdprApplies, &snapshot->purposeOne);
            snapshot->fingerprint = 0;
            if (tc || additional || gpp || sections || us) {
                NSString *choices = [NSString stringWithFormat:@"%@|%@|%@|%@|%@", tc ?: @"", additional ?: @"", gpp ?: @"", sections ?: @"", us ?: @""];
                snapshot->fingerprint = (uint64_t)choices.hash;
            }
        };
        if (NSThread.isMainThread) read();
        else dispatch_sync(dispatch_get_main_queue(), read);
    }

    /// 在系统主线程执行命名操作，并恰好回交一次原生结果。
    void NovaAdPrivacyRun(int operation, int64_t ticket, NovaPrivacyCompletion completion) {
        dispatch_async(dispatch_get_main_queue(), ^{
            switch (operation) {
                case 0: {
                    UpdateConsentInfo(ticket, completion, nil);
                    break;
                }
                case 1: {
                    s_LoadTicket = ticket;
                    SetLoadedForm(nil);
                    [UMPConsentForm loadWithCompletionHandler:^(UMPConsentForm *form, NSError *error) {
                        if (s_LoadTicket != ticket) return;
                        if (error == nil) SetLoadedForm(form);
                        completion(ticket, error == nil && form != nil, error ? (int)error.code : INT32_MIN);
                    }];
                    break;
                }
                case 2:
                case 3:
                case 4: {
                    UIViewController *controller = ForegroundPresenter();
                    if (!controller || s_PresentingTicket || (operation == 2 && !s_LoadedForm)) {
                        completion(ticket, 0, INT32_MIN);
                        break;
                    }

                    s_PresentingTicket = ticket;
                    UMPConsentFormPresentCompletionHandler onDismissed = ^(NSError *error) {
                        if (s_PresentingTicket != ticket) return;
                        s_PresentingTicket = 0;
                        completion(ticket, error == nil, error ? (int)error.code : INT32_MIN);
                    };
                    if (operation == 2) {
                        [s_LoadedForm presentFromViewController:controller completionHandler:onDismissed];
                        SetLoadedForm(nil);
                    } else if (operation == 3) {
                        [UMPConsentForm loadAndPresentIfRequiredFromViewController:controller completionHandler:onDismissed];
                    } else {
                        [UMPConsentForm presentPrivacyOptionsFormFromViewController:controller completionHandler:onDismissed];
                    }
                    break;
                }
                case 5: {
                    if (@available(iOS 14, *)) {
                        if (ATTrackingManager.trackingAuthorizationStatus != ATTrackingManagerAuthorizationStatusNotDetermined) {
                            completion(ticket, 1, INT32_MIN);
                            break;
                        }
                        NSString *purpose = [NSBundle.mainBundle objectForInfoDictionaryKey:@"NSUserTrackingUsageDescription"];
                        if (!s_PresentingTicket && ForegroundPresenter() && purpose.length > 0) {
                            s_PresentingTicket = ticket;
                            [ATTrackingManager requestTrackingAuthorizationWithCompletionHandler:^(ATTrackingManagerAuthorizationStatus status) {
                                dispatch_async(dispatch_get_main_queue(), ^{
                                    if (s_PresentingTicket != ticket) return;
                                    s_PresentingTicket = 0;
                                    completion(ticket, status != ATTrackingManagerAuthorizationStatusNotDetermined
                                        && ATTrackingManager.trackingAuthorizationStatus != ATTrackingManagerAuthorizationStatusNotDetermined, INT32_MIN);
                                });
                            }];
                            break;
                        }
                        // 系统仍未决定且当前不能展示，保留下一次恢复前台重试的机会。
                        completion(ticket, 0, INT32_MIN);
                        break;
                    }
                    completion(ticket, 1, INT32_MIN);
                    break;
                }
                default:
                    completion(ticket, 0, INT32_MIN);
                    break;
            }
        });
    }

    /// 释放未展示表单及它所属的加载身份。
    void NovaAdPrivacyDropLoadedForm(void) {
        dispatch_async(dispatch_get_main_queue(), ^{
            s_LoadTicket = 0;
            SetLoadedForm(nil);
        });
    }
}
