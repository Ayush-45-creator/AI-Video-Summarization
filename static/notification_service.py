import json
import os

from pywebpush import webpush, WebPushException


VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY")
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY")
VAPID_CLAIM_EMAIL = os.getenv(
    "VAPID_CLAIM_EMAIL",
    "mailto:admin@example.com"
)


# Stores browser push subscriptions.
#
# For your college project this is fine.
#
# For production, move this into a database.
push_subscriptions = {}


def get_vapid_public_key():

    return VAPID_PUBLIC_KEY


def save_subscription(subscription):

    if not subscription:
        return False

    endpoint = subscription.get("endpoint")

    if not endpoint:
        return False

    push_subscriptions[endpoint] = subscription

    print(
        f"Push subscription saved: {endpoint[:80]}..."
    )

    return True


def remove_subscription(endpoint):

    if endpoint in push_subscriptions:

        del push_subscriptions[endpoint]

        print(
            f"Push subscription removed: {endpoint[:80]}..."
        )


def send_push_notification(
    title,
    body,
    url="/",
    job_id=None
):

    if not VAPID_PRIVATE_KEY:

        print(
            "VAPID_PRIVATE_KEY is not configured."
        )

        return False


    if not push_subscriptions:

        print(
            "No push subscriptions available."
        )

        return False


    payload = {

        "title": title,

        "body": body,

        "url": url,

        "tag":
            f"ai-video-{job_id}"
            if job_id
            else "ai-video-complete",

        "icon":
            "/static/icon-192.png",

        "badge":
            "/static/icon-192.png"

    }


    expired = []


    for endpoint, subscription in list(
        push_subscriptions.items()
    ):

        try:

            webpush(

                subscription_info=subscription,

                data=json.dumps(payload),

                vapid_private_key=
                    VAPID_PRIVATE_KEY,

                vapid_claims={
                    "sub":
                        VAPID_CLAIM_EMAIL
                }

            )

            print(
                "Push notification sent successfully."
            )


        except WebPushException as error:

            print(
                "Push notification failed:"
            )

            print(error)


            # Subscription is no longer valid.
            if getattr(
                error,
                "response",
                None
            ) is not None:

                status_code = (
                    error.response.status_code
                )

                if status_code in [404, 410]:

                    expired.append(endpoint)


        except Exception as error:

            print(
                "Unexpected push notification error:"
            )

            print(error)


    for endpoint in expired:

        remove_subscription(endpoint)


    return True