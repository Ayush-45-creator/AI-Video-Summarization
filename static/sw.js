self.addEventListener("install", event => {
    console.log("AI Video Study Assistant Service Worker installed");

    self.skipWaiting();
});


self.addEventListener("activate", event => {
    event.waitUntil(
        self.clients.claim()
    );
});


self.addEventListener("push", event => {

    let data = {};

    try {
        data = event.data ? event.data.json() : {};
    } catch (error) {
        console.error("Push data parsing error:", error);

        data = {
            title: "AI Study Report Ready!",
            body: "Your video has finished processing.",
            url: "/"
        };
    }


    const title =
        data.title ||
        "AI Study Report Ready! 🎉";


    const options = {

        body:
            data.body ||
            "Your AI study report is ready.",

        icon:
            data.icon ||
            "/static/icon-192.png",

        badge:
            data.badge ||
            "/static/icon-192.png",

        tag:
            data.tag ||
            "ai-video-study-complete",

        renotify: true,

        requireInteraction: true,

        data: {
            url:
                data.url ||
                "/"
        }

    };


    event.waitUntil(
        self.registration.showNotification(
            title,
            options
        )
    );

});


self.addEventListener("notificationclick", event => {

    event.notification.close();


    const url =
        event.notification.data &&
        event.notification.data.url
            ? event.notification.data.url
            : "/";


    event.waitUntil(

        clients.matchAll({
            type: "window",
            includeUncontrolled: true
        })

        .then(clientList => {

            for (const client of clientList) {

                if ("focus" in client) {

                    client.navigate(url);

                    return client.focus();

                }

            }


            if (clients.openWindow) {

                return clients.openWindow(url);

            }

        })

    );

});