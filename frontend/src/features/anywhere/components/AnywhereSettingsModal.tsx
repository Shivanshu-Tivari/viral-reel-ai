"use client";

import React, { useState, useEffect } from "react";
import { X, Settings, ShieldAlert, RefreshCw, Key, Plus, Trash2, CheckCircle2 } from "lucide-react";
import { AnywhereSettings } from "../types";

interface AnywhereSettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  settings: AnywhereSettings | null;
  onSaveSettings: (blocklist: string[], ytKey?: string) => Promise<void>;
  onUpdateEngine: () => Promise<string>;
}

export default function AnywhereSettingsModal({
  isOpen,
  onClose,
  settings,
  onSaveSettings,
  onUpdateEngine
}: AnywhereSettingsModalProps) {
  const [blocklist, setBlocklist] = useState<string[]>([]);
  const [newDomain, setNewDomain] = useState("");
  const [ytKey, setYtKey] = useState("");
  const [isUpdatingEngine, setIsUpdatingEngine] = useState(false);
  const [engineMessage, setEngineMessage] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);

  useEffect(() => {
    if (settings) {
      setBlocklist(settings.blocklist || []);
      setYtKey(settings.youtube_api_key || "");
    }
  }, [settings]);

  if (!isOpen) return null;

  const handleAddDomain = () => {
    const clean = newDomain.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/\/.*$/, "");
    if (clean && !blocklist.includes(clean)) {
      setBlocklist([...blocklist, clean]);
      setNewDomain("");
    }
  };

  const handleRemoveDomain = (domain: string) => {
    setBlocklist(blocklist.filter((d) => d !== domain));
  };

  const handleSave = async () => {
    setIsSaving(true);
    try {
      await onSaveSettings(blocklist, ytKey.trim() || undefined);
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 2500);
    } finally {
      setIsSaving(false);
    }
  };

  const handleEngineUpdate = async () => {
    setIsUpdatingEngine(true);
    setEngineMessage(null);
    try {
      const msg = await onUpdateEngine();
      setEngineMessage(msg);
    } catch (err: any) {
      setEngineMessage(err.message || "Failed to update downloader engine.");
    } finally {
      setIsUpdatingEngine(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-[#E2DCCE] max-w-lg w-full p-6 shadow-xl space-y-5 animate-scaleUp max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between pb-3 border-b border-[#E2DCCE]">
          <div className="flex items-center gap-2">
            <Settings className="w-5 h-5 text-[#D4603A]" />
            <h3 className="font-playfair text-xl font-bold text-[#161616]">Anywhere Downloader Settings</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-black/5 text-[#161616]/60 hover:text-[#161616]"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 1. Downloader Engine */}
        <div className="p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <span className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70 block">
                Downloader Core Engine
              </span>
              <span className="text-xs text-[#161616]/60 font-mono">
                yt-dlp version: {settings?.ytdlp_version || "Checking..."}
              </span>
            </div>
            <button
              type="button"
              onClick={handleEngineUpdate}
              disabled={isUpdatingEngine}
              className="px-3 py-1.5 bg-[#161616] hover:bg-[#333] text-white rounded-lg text-xs font-medium shadow-xs transition-all flex items-center gap-1.5 disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isUpdatingEngine ? "animate-spin text-[#D4603A]" : ""}`} />
              {isUpdatingEngine ? "Updating..." : "Update Engine"}
            </button>
          </div>
          {engineMessage && (
            <p className="text-xs text-[#D4603A] font-medium pt-1">{engineMessage}</p>
          )}
        </div>

        {/* 2. Custom Domain Blocklist */}
        <div className="space-y-3">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70 flex items-center gap-1.5">
              <ShieldAlert className="w-3.5 h-3.5 text-[#D4603A]" />
              Domain Blocklist (Forbidden URLs)
            </span>
            <span className="text-[11px] text-[#161616]/50">
              Any download requests matching these domains will be rejected immediately.
            </span>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={newDomain}
              onChange={(e) => setNewDomain(e.target.value)}
              placeholder="e.g. example.com"
              className="flex-1 p-2 bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg text-xs font-mono text-[#161616] focus:outline-none focus:ring-1 focus:ring-[#D4603A]"
            />
            <button
              type="button"
              onClick={handleAddDomain}
              className="px-3 py-2 bg-[#FAF7F2] hover:bg-[#F2EDE4] border border-[#E2DCCE] rounded-lg text-xs font-medium text-[#161616] flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5 text-[#D4603A]" />
              Add
            </button>
          </div>

          <div className="max-h-36 overflow-y-auto space-y-1 pr-1">
            {blocklist.length === 0 ? (
              <span className="text-xs text-[#161616]/40 italic block p-2">No custom domains blocked yet.</span>
            ) : (
              blocklist.map((domain) => (
                <div
                  key={domain}
                  className="flex items-center justify-between p-2 bg-[#FAF7F2] rounded-lg border border-[#E2DCCE] text-xs font-mono"
                >
                  <span className="text-[#161616]">{domain}</span>
                  <button
                    type="button"
                    onClick={() => handleRemoveDomain(domain)}
                    className="text-[#161616]/50 hover:text-red-600"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>

        {/* 3. Optional YouTube Data API v3 Key for Searching */}
        <div className="space-y-2 pt-2 border-t border-[#E2DCCE]">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70 flex items-center gap-1.5">
              <Key className="w-3.5 h-3.5 text-[#D4603A]" />
              Optional Video Search Key (YouTube Data API v3)
            </span>
            <span className="text-[11px] text-[#161616]/50">
              Powers the in-app video search box to find videos without leaving the app.
            </span>
          </div>
          <input
            type="password"
            value={ytKey}
            onChange={(e) => setYtKey(e.target.value)}
            placeholder="AIzaSy..."
            className="w-full p-2.5 bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg text-xs font-mono text-[#161616] focus:outline-none focus:ring-1 focus:ring-[#D4603A]"
          />
        </div>

        {/* Save Footer */}
        <div className="pt-3 border-t border-[#E2DCCE] flex items-center justify-between">
          {saveSuccess ? (
            <span className="text-xs text-green-600 font-medium flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5" /> Settings saved!
            </span>
          ) : <span />}

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl border border-[#E2DCCE] text-xs font-medium text-[#161616] hover:bg-[#FAF7F2]"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={isSaving}
              className="px-5 py-2 bg-[#D4603A] hover:bg-[#bf5230] text-white rounded-xl text-xs font-medium shadow-sm transition-all disabled:opacity-50"
            >
              {isSaving ? "Saving..." : "Save Settings"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
