// macOS 26+ 自带 AI 超分（VTLowLatencySuperResolutionScaler，1.5 倍）：stdin 读 NV12 原始帧，stdout 写放大后的 NV12。
// 编译：swiftc -O vt_upscale.swift -o vt_upscale    用法：见 upscale.sh
import Foundation
import VideoToolbox
import CoreMedia
setvbuf(stdout, nil, _IOFBF, 1 << 22)
let w = Int(CommandLine.arguments[1])!, h = Int(CommandLine.arguments[2])!, f: Float = 1.5
func die(_ s: String) -> Never { FileHandle.standardError.write((s + "\n").data(using: .utf8)!); exit(1) }
guard #available(macOS 26.0, *) else { die("需要 macOS 26 以上") }
guard VTLowLatencySuperResolutionScalerConfiguration.isSupported else { die("本机不支持") }
let cfg = VTLowLatencySuperResolutionScalerConfiguration(frameWidth: w, frameHeight: h, scaleFactor: f)
func pool(_ a: [String: Any]) -> CVPixelBufferPool { var p: CVPixelBufferPool?; CVPixelBufferPoolCreate(nil, nil, a as CFDictionary, &p); guard let p else { die("建缓冲池失败") }; return p }
var sa = cfg.sourcePixelBufferAttributes, da = cfg.destinationPixelBufferAttributes
sa[kCVPixelBufferPixelFormatTypeKey as String] = kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
da[kCVPixelBufferPixelFormatTypeKey as String] = kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
let sp = pool(sa), dp = pool(da), proc = VTFrameProcessor()
func buf(_ p: CVPixelBufferPool) -> CVPixelBuffer { var b: CVPixelBuffer?; CVPixelBufferPoolCreatePixelBuffer(nil, p, &b); guard let b else { die("取缓冲失败") }; return b }
func each(_ b: CVPixelBuffer, _ g: (UnsafeMutableRawPointer, Int) -> Bool) -> Bool {  // 逐行处理 Y、UV 两个平面
  CVPixelBufferLockBaseAddress(b, []); defer { CVPixelBufferUnlockBaseAddress(b, []) }
  for p in 0..<2 { let base = CVPixelBufferGetBaseAddressOfPlane(b, p)!, st = CVPixelBufferGetBytesPerRowOfPlane(b, p), n = CVPixelBufferGetWidth(b)
    for y in 0..<CVPixelBufferGetHeightOfPlane(b, p) { if !g(base + y * st, n) { return false } } }
  return true
}
do { try proc.startSession(configuration: cfg) } catch { die("启动失败 \(error)") }
var i: Int64 = 0
while true {
  let s = buf(sp), d = buf(dp)
  if !each(s, { fread($0, 1, $1, stdin) == $1 }) { break }
  let t = CMTime(value: i, timescale: 24)
  guard let sf = VTFrameProcessorFrame(buffer: s, presentationTimeStamp: t), let df = VTFrameProcessorFrame(buffer: d, presentationTimeStamp: t) else { die("建帧失败") }
  let done = DispatchSemaphore(value: 0); var fail: Error?  // 必须等这一帧真正算完再写出，否则会错帧
  proc.process(parameters: VTLowLatencySuperResolutionScalerParameters(sourceFrame: sf, destinationFrame: df)) { (_, e: Error?) in fail = e; done.signal() }
  done.wait(); if let fail { die("第 \(i) 帧失败 \(fail)") }
  if !each(d, { fwrite($0, 1, $1, stdout) == $1 }) { die("写出失败") }
  i += 1
}
proc.endSession(); fflush(stdout); FileHandle.standardError.write("\(i) 帧\n".data(using: .utf8)!)
