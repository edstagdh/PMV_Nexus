package com.pmvnexus.app

import android.util.Base64
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec

/** The app lock: a PIN (kept only as a salted PBKDF2 hash) and, if wanted, the fingerprint / face unlock. */
object Lock {
    private const val ITERATIONS = 120_000

    private fun hash(pin: String, salt: ByteArray): ByteArray {
        val spec = PBEKeySpec(pin.toCharArray(), salt, ITERATIONS, 256)
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
    }

    fun setPin(prefs: Prefs, pin: String) {
        val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }
        prefs.pinSalt = Base64.encodeToString(salt, Base64.NO_WRAP)
        prefs.pinHash = Base64.encodeToString(hash(pin, salt), Base64.NO_WRAP)
    }

    fun removePin(prefs: Prefs) {
        prefs.pinHash = ""
        prefs.pinSalt = ""
        prefs.biometric = false
    }

    fun check(prefs: Prefs, pin: String): Boolean {
        if (!prefs.hasPin) return true
        val salt = runCatching { Base64.decode(prefs.pinSalt, Base64.NO_WRAP) }.getOrNull() ?: return false
        val want = runCatching { Base64.decode(prefs.pinHash, Base64.NO_WRAP) }.getOrNull() ?: return false
        return MessageDigest.isEqual(hash(pin, salt), want)
    }

    fun biometricAvailable(activity: FragmentActivity): Boolean =
        BiometricManager.from(activity).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_WEAK) == BiometricManager.BIOMETRIC_SUCCESS

    fun promptBiometric(activity: FragmentActivity, title: String, cancel: String, onSuccess: () -> Unit) {
        val prompt = BiometricPrompt(activity, ContextCompat.getMainExecutor(activity), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) = onSuccess()
        })
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle(title)
            .setNegativeButtonText(cancel)
            .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_WEAK)
            .build()
        prompt.authenticate(info)
    }
}
