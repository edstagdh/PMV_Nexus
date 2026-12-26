// PMV Nexus for Android (4.3.0): phones, tablets and Android TV. Built by .github/workflows/release.yml
// (job "android") with Gradle 8.11.1 -- no wrapper is kept in the repository.
//
// 4.3.1: Maven Central answers GitHub's shared runners with "429 Too Many Requests" (its rate limits), so
// everything that isn't Google's comes from Google Cloud Storage's mirror of Maven Central first
// (https://maven-central.storage.googleapis.com/index.html); Maven Central itself and the Gradle Plugin
// Portal are only asked for what the mirror doesn't have. Google's Maven (Android Gradle Plugin, AndroidX,
// Media3...) is asked only for its own groups. (Written out twice: pluginManagement {} is compiled on its
// own and can't use functions from the rest of this file.)
pluginManagement {
    repositories {
        google {
            content {
                includeGroupByRegex("com\\.android.*")
                includeGroupByRegex("com\\.google.*")
                includeGroupByRegex("androidx.*")
            }
        }
        maven {
            name = "MavenCentralMirror"
            url = uri("https://maven-central.storage-download.googleapis.com/maven2/")
        }
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google {
            content {
                includeGroupByRegex("com\\.android.*")
                includeGroupByRegex("com\\.google.*")
                includeGroupByRegex("androidx.*")
            }
        }
        maven {
            name = "MavenCentralMirror"
            url = uri("https://maven-central.storage-download.googleapis.com/maven2/")
        }
        mavenCentral()
    }
}
rootProject.name = "PMVNexus"
include(":app")
