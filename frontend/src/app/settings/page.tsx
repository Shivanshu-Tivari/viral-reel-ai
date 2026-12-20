"use client";

import { useState, useEffect } from "react";
import {
  Key,
  Shield,
  Save,
  Check,
  Languages,
  Film,
  Lock,
  Eye,
  EyeOff,
  ExternalLink,
  Sparkles,
} from "lucide-react";
import { getSettings, saveSettings, getSupportedLanguages } from "@/lib/api";
import { SettingsResponse, LanguageOption } from "@/lib/types";

export default function SettingsPage() {
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [languages, setLanguages] = useState<LanguageOption[]>([]);

  // Form fields
  const [geminiKey, setGeminiKey] = useState("");
  const [claudeKey, setClaudeKey] = useState("");
  const [youtubeKey, setYoutubeKey] = useState("");
  const [defaultLanguage, setDefaultLanguage] = useState("en");
  const [defaultResolution, setDefaultResolution] = useState("1080x1920");
  const [defaultNiche, setDefaultNiche] = useState("general");
  const [defaultCountry, setDefaultCountry] = useState("US");

  const [showKeys, setShowKeys] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [savedSuccess, setSavedSuccess] = useState(false);

  useEffect(() => {
    getSettings()
      .then((data) => {
        setSettings(data);
        setDefaultLanguage(data.default_language);
        setDefaultResolution(data.default_resolution);
        setDefaultNiche(data.default_niche);
        setDefaultCountry(data.default_country);
      })
      .catch(console.error);

    getSupportedLanguages().then(setLanguages).catch(console.error);
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    try {
      await saveSettings({
        gemini_api_key: geminiKey.trim() || undefined,
        claude_api_key: claudeKey.trim() || undefined,
        youtube_api_key: youtubeKey.trim() || undefined,
        default_language: defaultLanguage,
        default_resolution: defaultResolution,
        default_niche: defaultNiche,
        default_country: defaultCountry,
      });

      // Refresh settings
      const updated = await getSettings();
      setSettings(updated);
      setGeminiKey("");
      setClaudeKey("");
      setYoutubeKey("");
      setSavedSuccess(true);
      setTimeout(() => setSavedSuccess(false), 3000);
    } catch (e) {
      console.error(e);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-8 pb-12">
      {/* Title */}
      <div className="border-b border-[#E2DCCE] pb-4">
        <h1 className="font-playfair text-3xl font-bold text-[#161616]">Studio Settings & Security</h1>
        <p className="text-xs sm:text-sm text-[#161616]/75 mt-1">
          Manage encrypted API credentials and export defaults.
        </p>
      </div>

      {/* Security Vault Notice */}
      <div className="p-4 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl flex items-start gap-3 shadow-sm">
        <Shield className="w-5 h-5 text-[#D4603A] shrink-0 mt-0.5" />
        <div className="text-xs text-[#161616]/80 space-y-1">
          <p className="font-semibold text-[#161616]">Cryptographic Vault Security:</p>
          <p>
            Your API keys are encrypted at rest using AES-256 / Fernet encryption with machine-derived keys. Keys are never saved to plain text files, never exposed in console logs, and displayed masked in the UI.
          </p>
        </div>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        {/* API Keys Card */}
        <div className="card-white p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-[#E2DCCE] pb-3">
            <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold flex items-center gap-2">
              <Key className="w-4 h-4 text-[#D4603A]" />
              AI & Platform API Keys
            </span>
            <button
              type="button"
              onClick={() => setShowKeys(!showKeys)}
              className="text-xs text-[#737373] hover:text-[#161616] flex items-center gap-1 font-mono"
            >
              {showKeys ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              {showKeys ? "Hide Input" : "Show Input"}
            </button>
          </div>

          {/* Gemini API Key */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-[#161616] flex items-center gap-1.5">
                Google Gemini API Key
                {settings?.gemini_configured && (
                  <span className="badge-tag px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] border border-emerald-200">
                    Active: {settings.gemini_masked_key}
                  </span>
                )}
              </label>
              <a
                href="https://aistudio.google.com/app/apikey"
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-[#D4603A] hover:underline flex items-center gap-1"
              >
                Get Free Key <ExternalLink className="w-3 h-3" />
              </a>
            </div>
            <input
              type={showKeys ? "text" : "password"}
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
              placeholder={settings?.gemini_configured ? "Enter new key to replace..." : "AIzaSy..."}
              className="w-full px-3.5 py-2.5 rounded-lg bg-[#FAF7F2] border border-[#E2DCCE] text-xs font-mono text-[#161616] outline-none focus:ring-1 focus:ring-[#D4603A]"
            />
          </div>

          {/* Claude API Key */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-[#161616] flex items-center gap-1.5">
                Anthropic Claude API Key
                {settings?.claude_configured && (
                  <span className="badge-tag px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] border border-emerald-200">
                    Active: {settings.claude_masked_key}
                  </span>
                )}
              </label>
              <a
                href="https://console.anthropic.com/"
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-[#D4603A] hover:underline flex items-center gap-1"
              >
                Get Key <ExternalLink className="w-3 h-3" />
              </a>
            </div>
            <input
              type={showKeys ? "text" : "password"}
              value={claudeKey}
              onChange={(e) => setClaudeKey(e.target.value)}
              placeholder={settings?.claude_configured ? "Enter new key to replace..." : "sk-ant-..."}
              className="w-full px-3.5 py-2.5 rounded-lg bg-[#FAF7F2] border border-[#E2DCCE] text-xs font-mono text-[#161616] outline-none focus:ring-1 focus:ring-[#D4603A]"
            />
          </div>

          {/* YouTube Data API Key */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-[#161616] flex items-center gap-1.5">
                YouTube Data API v3 Key
                {settings?.youtube_configured && (
                  <span className="badge-tag px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] border border-emerald-200">
                    Active: {settings.youtube_masked_key}
                  </span>
                )}
              </label>
              <a
                href="https://console.cloud.google.com/apis/library/youtube.googleapis.com"
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-[#D4603A] hover:underline flex items-center gap-1"
              >
                Free 10K Quota <ExternalLink className="w-3 h-3" />
              </a>
            </div>
            <input
              type={showKeys ? "text" : "password"}
              value={youtubeKey}
              onChange={(e) => setYoutubeKey(e.target.value)}
              placeholder={settings?.youtube_configured ? "Enter new key to replace..." : "AIzaSy..."}
              className="w-full px-3.5 py-2.5 rounded-lg bg-[#FAF7F2] border border-[#E2DCCE] text-xs font-mono text-[#161616] outline-none focus:ring-1 focus:ring-[#D4603A]"
            />
          </div>
        </div>

        {/* Studio Defaults Card */}
        <div className="card-white p-6 space-y-4">
          <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold block border-b border-[#E2DCCE] pb-3">
            Default Production Preferences
          </span>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {/* Default Language */}
            <div>
              <label className="block text-xs font-medium text-[#161616] mb-1">
                Default Subtitles Language
              </label>
              <select
                value={defaultLanguage}
                onChange={(e) => setDefaultLanguage(e.target.value)}
                className="w-full text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] outline-none"
              >
                {languages.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Default Resolution */}
            <div>
              <label className="block text-xs font-medium text-[#161616] mb-1">
                Default Resolution
              </label>
              <select
                value={defaultResolution}
                onChange={(e) => setDefaultResolution(e.target.value)}
                className="w-full text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] outline-none"
              >
                <option value="1080x1920">1080x1920 (Full HD)</option>
                <option value="720x1280">720x1280 (Fast 720p)</option>
                <option value="2160x3840">2160x3840 (4K)</option>
              </select>
            </div>

            {/* Default Country */}
            <div>
              <label className="block text-xs font-medium text-[#161616] mb-1">
                Default Trend Region
              </label>
              <select
                value={defaultCountry}
                onChange={(e) => setDefaultCountry(e.target.value)}
                className="w-full text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] outline-none font-mono"
              >
                <option value="US">United States (US)</option>
                <option value="GB">United Kingdom (UK)</option>
                <option value="IN">India (IN)</option>
                <option value="CA">Canada (CA)</option>
                <option value="AU">Australia (AU)</option>
              </select>
            </div>

            {/* Default Niche */}
            <div>
              <label className="block text-xs font-medium text-[#161616] mb-1">
                Primary Content Niche
              </label>
              <input
                type="text"
                value={defaultNiche}
                onChange={(e) => setDefaultNiche(e.target.value)}
                placeholder="e.g. tech, gaming, productivity, comedy"
                className="w-full px-3 py-2 rounded-lg bg-[#FAF7F2] border border-[#E2DCCE] text-xs text-[#161616] outline-none"
              />
            </div>
          </div>
        </div>

        {/* Submit */}
        <div className="flex items-center justify-between pt-2">
          {savedSuccess ? (
            <span className="flex items-center gap-1.5 text-xs text-emerald-700 font-semibold">
              <Check className="w-4 h-4" /> Settings encrypted and saved successfully!
            </span>
          ) : (
            <span />
          )}

          <button
            type="submit"
            disabled={isSaving}
            className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-[#D4603A] hover:bg-[#C0522E] text-white font-medium text-xs shadow-md transition-all disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {isSaving ? "Encrypting & Saving..." : "Save Settings"}
          </button>
        </div>
      </form>
    </div>
  );
}
