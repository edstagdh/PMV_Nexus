// PMV Nexus for Android (4.3.0): phones, tablets and Android TV. Built by .github/workflows/release.yml
// (job "android") with Gradle 8.11.1 -- no wrapper is kept in the repository.
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "PMVNexus"
include(":app")
